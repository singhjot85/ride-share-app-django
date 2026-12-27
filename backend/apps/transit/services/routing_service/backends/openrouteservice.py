"""
OpenRouteService routing backend implementation using the GeoJSON directions API.
"""

from __future__ import annotations

import logging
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
    from django.contrib.gis.geos import Point

    from apps.transit.services.routing_service.parsers.base import BaseRouteParser

logger = logging.getLogger(__name__)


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
            status_code = exc.response.status_code if exc.response is not None else "?"
            raise RoutingProviderError(
                f"OpenRouteService returned HTTP {status_code}."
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

    def fetch_routes(
        self,
        origin: Point,
        destination: Point,
        *,
        profile: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Request and parse road-following route dicts from OpenRouteService.

        Side effects:
            Performs an outbound HTTP POST request to OpenRouteService.

        Raises:
            RoutingProviderError: If the profile has no parser, HTTP fails, or
                response payload cannot be parsed.
        """
        eff_profile = profile or self._default_profile
        parser = self._get_parser(eff_profile)
        payload: dict[str, object] = {
            "coordinates": [[origin.x, origin.y], [destination.x, destination.y]],
        }

        started = time.monotonic()
        raw = self._request_geojson(eff_profile, payload)
        routes = parser.parse(raw, self.provider_name)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "ORS route fetch completed profile=%s count=%d elapsed_ms=%d",
            eff_profile,
            len(routes),
            elapsed_ms,
        )
        return routes
