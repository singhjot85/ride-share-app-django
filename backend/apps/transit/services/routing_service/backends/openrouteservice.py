"""
OpenRouteService routing backend implementation using the GeoJSON directions API.
"""

from __future__ import annotations

import logging
import math
import time
from typing import TYPE_CHECKING, Any

import requests

# Importing parsers package triggers auto-registration into openroute_parser_registry.
from apps.transit.services.routing_service import parsers as _parsers  # noqa: F401
from apps.transit.services.routing_service.backends.base import BaseRoutingBackend
from apps.transit.services.routing_service.backends.http import HttpBackendMixin
from apps.transit.services.routing_service.exceptions import (
    RoutingConfigurationError,
    RoutingProviderError,
)
from apps.transit.services.routing_service.registry import openroute_parser_registry

if TYPE_CHECKING:
    from collections.abc import Mapping

    from core.utils.registry.class_registry import ClassRegistry
    from django.contrib.gis.geos import LineString, Point

    from apps.transit.services.routing_service.parsers.base import BaseRouteParser

logger = logging.getLogger(__name__)

MAX_ORS_ALTERNATIVES = 3
LONG_ROUTE_ALTERNATIVES_ERROR_CODE = 2004
ALTERNATIVES_DISTANCE_LIMIT_M = 100_000
DETOUR_MAX_DISTANCE_RATIO = 1.35
DETOUR_MIN_DISTANCE_RATIO = 1.015
DETOUR_FRACTIONS = (0.5, 0.4, 0.6)
MAX_DETOUR_ATTEMPTS = 6


def _segment_distance_m(start: tuple[float, float], end: tuple[float, float]) -> float:
    """Approximate great-circle distance in metres between two (lng, lat) points."""
    mean_lat = math.radians((start[1] + end[1]) / 2.0)
    dx = (end[0] - start[0]) * math.cos(mean_lat) * 111_320.0
    dy = (end[1] - start[1]) * 111_320.0
    return math.hypot(dx, dy)


def _path_point_at_fraction(path: LineString, fraction: float) -> tuple[float, float]:
    """Interpolate a (lng, lat) point at ``fraction`` of a line's length."""
    coords = path.coords
    lengths = [
        _segment_distance_m(coords[index], coords[index + 1])
        for index in range(len(coords) - 1)
    ]
    total = sum(lengths)
    if total <= 0:
        return float(coords[0][0]), float(coords[0][1])
    target = total * max(0.0, min(1.0, fraction))
    walked = 0.0
    for index, segment in enumerate(lengths):
        if walked + segment >= target and segment > 0:
            ratio = (target - walked) / segment
            start, end = coords[index], coords[index + 1]
            return (
                float(start[0] + (end[0] - start[0]) * ratio),
                float(start[1] + (end[1] - start[1]) * ratio),
            )
        walked += segment
    return float(coords[-1][0]), float(coords[-1][1])


def _detour_waypoint(
    path: LineString,
    fraction: float,
    offset_km: float,
    side: int,
) -> tuple[float, float]:
    """Return a (lng, lat) waypoint offset perpendicular to ``path``."""
    lng, lat = _path_point_at_fraction(path, fraction)
    before = _path_point_at_fraction(path, max(0.0, fraction - 0.01))
    after = _path_point_at_fraction(path, min(1.0, fraction + 0.01))
    direction_x = (after[0] - before[0]) * math.cos(math.radians(lat))
    direction_y = after[1] - before[1]
    norm = math.hypot(direction_x, direction_y)
    if norm <= 0:
        return lng, lat
    perpendicular_x = -direction_y / norm * side
    perpendicular_y = direction_x / norm * side
    delta_lat = perpendicular_y * offset_km / 111.32
    delta_lng = perpendicular_x * offset_km / (111.32 * math.cos(math.radians(lat)))
    return lng + delta_lng, lat + delta_lat


def _route_signature(route: dict[str, Any]) -> tuple[float, float, int]:
    """Build a coarse uniqueness signature for a normalized route dict."""
    path = route["path"]
    midpoint = _path_point_at_fraction(path, 0.5)
    return (
        round(midpoint[0], 2),
        round(midpoint[1], 2),
        round(int(route["distance_m"]) / 1000),
    )


class OpenRouteServiceBackend(HttpBackendMixin, BaseRoutingBackend):
    """
    Routing backend that fetches road-following routes from OpenRouteService.

    Stays decoupled from host ``app_settings``: the caller supplies ``base_url``,
    ``api_key``, ``timeout_s``, and optional ``parser_registry``. ``RoutingService``
    injects ``api_key`` fresh via ``BaseService.get_backend_init_kwargs()`` and
    ``get_credentials()``.
    """

    provider_name = "openrouteservice"
    default_headers = {
        "Content-Type": "application/json",
        "Accept": "application/geo+json, application/json",
    }

    def __init__(
        self,
        *args: Any,
        base_url: str,
        api_key: str,
        default_profile: str = "driving-hgv",
        headers: Mapping[str, str] | None = None,
        timeout_s: int = 10,
        parser_registry: ClassRegistry | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Configure HTTP defaults, ``Authorization`` header, and parser registry.

        Args:
            base_url (str): OpenRouteService API base URL.
            api_key (str): API key injected into ``Authorization`` header at init.
            default_profile (str, optional): Fallback profile when callers omit one.
            headers (Mapping[str, str], optional): Extra default request headers.
            timeout_s (int, optional): Request timeout in seconds. Defaults to 10.
            parser_registry (ClassRegistry, optional): Override for
                ``openroute_parser_registry``.

        Raises:
            RoutingConfigurationError: If ``api_key`` is blank.
        """
        clean_key = (api_key or "").strip()
        if not clean_key:
            raise RoutingConfigurationError("OpenRouteService api_key is required.")

        init_headers = dict(headers or {})
        init_headers["Authorization"] = clean_key
        super().__init__(
            *args,
            base_url=base_url,
            headers=init_headers,
            timeout_s=timeout_s,
            **kwargs,
        )
        self._default_profile = default_profile
        self._parser_registry = (
            parser_registry
            if parser_registry is not None
            else openroute_parser_registry
        )

    def _get_parser(self, profile: str) -> BaseRouteParser:
        """
        Instantiate the registered response parser for ``profile``.
        """
        parser_cls: type[BaseRouteParser] | None = self._parser_registry.get(profile)
        if parser_cls is None:
            raise RoutingProviderError(
                f"No parser registered for OpenRouteService profile {profile!r}."
            )
        return parser_cls()

    def _request_geojson(
        self,
        profile: str,
        payload: dict[str, object],
    ) -> dict[str, object]:
        """
        POST a directions request to OpenRouteService and decode the JSON object.
        """
        path = f"v2/directions/{profile}/geojson"
        try:
            response = self.post(path, json_body=payload)
            response.raise_for_status()
            decoded = response.json()
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else None
            error_code: int | None = None
            if exc.response is not None:
                try:
                    error_body = exc.response.json()
                    raw_code = (error_body or {}).get("error", {}).get("code")
                    if raw_code is not None:
                        error_code = int(raw_code)
                except (ValueError, TypeError, AttributeError):
                    error_code = None
            status_label = status_code if status_code is not None else "?"
            raise RoutingProviderError(
                f"OpenRouteService returned HTTP {status_label}.",
                status_code=status_code,
                error_code=error_code,
            ) from exc
        except (requests.RequestException, ValueError) as exc:
            raise RoutingProviderError(
                f"OpenRouteService request failed: {exc}"
            ) from exc

        if not isinstance(decoded, dict):
            raise RoutingProviderError(
                "OpenRouteService returned a non-object JSON payload."
            )
        return decoded

    def _fetch_detour_routes(
        self,
        *,
        parser: BaseRouteParser,
        profile: str,
        origin: Point,
        destination: Point,
        existing: list[dict[str, Any]],
        limit: int,
    ) -> list[dict[str, Any]]:
        """Add distinct road routes via waypoints offset from the primary path."""
        routes = list(existing)
        if not routes or len(routes) >= limit:
            return routes
        primary = routes[0]
        primary_distance_m = int(primary["distance_m"])
        offset_km = min(30.0, max(8.0, primary_distance_m / 1000.0 * 0.09))
        attempts = [
            (fraction, side) for fraction in DETOUR_FRACTIONS for side in (-1, 1)
        ][:MAX_DETOUR_ATTEMPTS]
        seen_signatures = {_route_signature(route) for route in routes}
        base_coordinates = [[origin.x, origin.y], [destination.x, destination.y]]
        for fraction, side in attempts:
            if len(routes) >= limit:
                break
            via_lng, via_lat = _detour_waypoint(
                primary["path"], fraction, offset_km, side
            )
            payload = {
                "coordinates": [
                    base_coordinates[0],
                    [via_lng, via_lat],
                    base_coordinates[1],
                ]
            }
            try:
                raw = self._request_geojson(profile, payload)
                parsed = parser.parse(raw, self.provider_name)
            except RoutingProviderError as exc:
                logger.debug("ORS detour candidate skipped: %s", exc)
                continue
            for route in parsed:
                ratio = float(route["distance_m"]) / primary_distance_m
                if not (
                    DETOUR_MIN_DISTANCE_RATIO <= ratio <= DETOUR_MAX_DISTANCE_RATIO
                ):
                    continue
                signature = _route_signature(route)
                if signature in seen_signatures:
                    continue
                seen_signatures.add(signature)
                routes.append(route)
                break
        return routes[:limit]

    def fetch_routes(
        self,
        origin: Point,
        destination: Point,
        *,
        profile: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Request and parse road-following route dicts from OpenRouteService.

        Requests provider alternatives when ``limit`` exceeds one, clamping the
        provider's ``target_count`` to its supported maximum of three. When ORS
        rejects alternatives for long routes (error code 2004), retries once
        without alternatives. If the fallback route is longer than the
        alternatives distance cap, extra routes are fetched via offset detour
        waypoints so long trips still receive multiple options.

        Side effects:
            Performs one to three outbound HTTP POST requests on the normal
            path, or up to seven when synthesizing detour alternatives.

        Raises:
            RoutingProviderError: If the profile has no parser, HTTP fails, or
                response payload cannot be parsed.
        """
        eff_profile = profile or self._default_profile
        parser = self._get_parser(eff_profile)
        payload: dict[str, object] = {
            "coordinates": [[origin.x, origin.y], [destination.x, destination.y]],
        }
        requested_alternatives = False
        if limit is not None and int(limit) > 1:
            payload["alternative_routes"] = {
                "target_count": min(int(limit), MAX_ORS_ALTERNATIVES),
                "weight_factor": 1.4,
                "share_factor": 0.6,
            }
            requested_alternatives = True

        started = time.monotonic()
        long_route_fallback = False
        try:
            raw = self._request_geojson(eff_profile, payload)
        except RoutingProviderError as exc:
            if (
                requested_alternatives
                and exc.error_code == LONG_ROUTE_ALTERNATIVES_ERROR_CODE
            ):
                fallback_payload = {
                    key: value
                    for key, value in payload.items()
                    if key != "alternative_routes"
                }
                raw = self._request_geojson(eff_profile, fallback_payload)
                long_route_fallback = True
            else:
                raise
        routes = parser.parse(raw, self.provider_name)
        detour_added = 0
        if (
            long_route_fallback
            and limit is not None
            and int(limit) > 1
            and len(routes) < int(limit)
            and routes
            and int(routes[0]["distance_m"]) > ALTERNATIVES_DISTANCE_LIMIT_M
        ):
            before = len(routes)
            routes = self._fetch_detour_routes(
                parser=parser,
                profile=eff_profile,
                origin=origin,
                destination=destination,
                existing=routes,
                limit=min(int(limit), MAX_ORS_ALTERNATIVES),
            )
            detour_added = len(routes) - before
        elapsed_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "ORS route fetch completed profile=%s limit=%s alternatives=%s "
            "detours=%d count=%d elapsed_ms=%d",
            eff_profile,
            limit,
            requested_alternatives,
            detour_added,
            len(routes),
            elapsed_ms,
        )
        return routes
