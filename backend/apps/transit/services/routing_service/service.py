"""
RoutingService: decoupled route cache lookup, sub-path slicing, and backend dispatch.
"""

from __future__ import annotations

import traceback
import uuid
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from core.services.base import BaseService
from core.services.logging import queue_service_log
from django.contrib.gis.geos import LineString
from django.utils import timezone

from apps.transit.services.routing_service.contracts import (
    ProviderRoute,
    RouteProviderLogInput,
    RouteProviderLogOutput,
    RouteSuggestion,
)
from apps.transit.services.routing_service.exceptions import (
    RouteMismatchError,
    RouteNotFoundError,
    RoutingConfigurationError,
)

if TYPE_CHECKING:
    from uuid import UUID

    from django.contrib.gis.geos import Point

    from apps.transit.services.routing_service.backends.base import BaseRoutingBackend
    from apps.transit.services.routing_service.mixins import RouteCacheModelMixin


def _is_full_coverage(
    start_frac: float,
    end_frac: float,
    *,
    full_start_tolerance: float,
    full_end_tolerance: float,
) -> bool:
    """
    Return True when matched fractions cover essentially the entire cached route.
    """
    return start_frac <= full_start_tolerance and end_frac >= full_end_tolerance


def _ensure_linestring(geom: object) -> LineString:
    """
    Validate that a sliced geometry is a LineString with at least two points.
    """
    if not isinstance(geom, LineString) or len(geom.coords) < 2:
        raise RouteMismatchError(
            "Sliced route geometry must contain at least 2 points."
        )
    return geom


class BaseRoutingService(BaseService):
    """
    Resolves road-following routes through an injected route cache model and backend.

    Inherits ``BaseService`` so passing ``integration=<key_or_instance>`` injects
    ``self._integration`` for mock routing and on-demand ``get_credentials()`` lookup.
    All model access goes through ``RouteCacheModelMixin`` hooks so the service
    stays decoupled from concrete host models and ``app_settings``.
    """

    service_label = "TransitRoutingService"
    OUTPUT_CONTRACT = RouteSuggestion

    def get_backend_init_kwargs(
        self,
        backend_class: type[Any],
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Inject freshly decrypted integration credentials into backend init kwargs.

        Reads ``self.get_credentials()`` on demand so rotated or revoked keys
        take effect immediately without caching secrets on the service instance.
        """
        if self._integration is None:
            return {}

        return self.get_credentials()

    def _build_suggestion(
        self,
        route: Any,
        *,
        full_start_tolerance: float,
        full_end_tolerance: float,
    ) -> RouteSuggestion:
        """
        Convert an annotated cached route row into a ``RouteSuggestion``.
        """
        start_frac = float(getattr(route, "start_frac"))
        end_frac = float(getattr(route, "end_frac"))
        is_full = _is_full_coverage(
            start_frac,
            end_frac,
            full_start_tolerance=full_start_tolerance,
            full_end_tolerance=full_end_tolerance,
        )
        if is_full:
            path = route.path
            distance_m = route.distance_m
            duration_s = route.duration_s
        else:
            path = _ensure_linestring(getattr(route, "sliced_geom"))
            distance_m = max(1, int(round(float(getattr(route, "sliced_distance_m")))))
            duration_s = max(0, int(round(route.duration_s * (end_frac - start_frac))))

        return RouteSuggestion(
            route_id=str(route.pk),
            path=path,
            distance_m=distance_m,
            duration_s=duration_s,
            is_sliced=not is_full,
            source="cache",
            expires_on=route.expires_on,
            profile=route.profile,
        )

    def find_cached_routes(
        self,
        route_model: type[RouteCacheModelMixin],
        origin: Point,
        destination: Point,
        *,
        radius_m: int,
        profile: str,
        full_start_tolerance: float = 0.01,
        full_end_tolerance: float = 0.99,
        limit: int = 3,
    ) -> list[RouteSuggestion]:
        """
        Return non-expired cached routes matching ``origin -> destination`` in order.
        """
        rows = route_model.find_matching_routes(
            origin,
            destination,
            radius_m=radius_m,
            profile=profile,
            limit=limit,
            now=timezone.now(),
        )
        return [
            self._build_suggestion(
                row,
                full_start_tolerance=full_start_tolerance,
                full_end_tolerance=full_end_tolerance,
            )
            for row in rows
        ]

    @staticmethod
    def _persist_provider_routes(
        route_model: type[RouteCacheModelMixin],
        provider_routes: list[ProviderRoute],
        *,
        origin: Point,
        destination: Point,
        profile: str,
        expire_after_seconds: int,
    ) -> list[RouteSuggestion]:
        """
        Persist fetched backend routes using ``route_model.record_route``.
        """
        expires_on = timezone.now() + timedelta(seconds=expire_after_seconds)
        suggestions: list[RouteSuggestion] = []
        for route in provider_routes:
            saved = route_model.record_route(
                origin=origin,
                destination=destination,
                path=route.path,
                distance_m=route.distance_m,
                duration_s=route.duration_s,
                provider=route.provider,
                profile=profile,
                expires_on=expires_on,
            )
            suggestions.append(
                RouteSuggestion(
                    route_id=str(saved.pk),
                    path=saved.path,
                    distance_m=saved.distance_m,
                    duration_s=saved.duration_s,
                    is_sliced=False,
                    source="provider",
                    expires_on=saved.expires_on,
                    profile=saved.profile,
                )
            )
        return suggestions

    def suggest_routes(
        self,
        route_model: type[RouteCacheModelMixin],
        origin: Point,
        destination: Point,
        *,
        backend: BaseRoutingBackend | None = None,
        backend_class: str | type[Any] | None = None,
        backend_kwargs: dict[str, Any] | None = None,
        radius_m: int,
        profile: str,
        expire_after_seconds: int,
        full_start_tolerance: float = 0.01,
        full_end_tolerance: float = 0.99,
        limit: int = 3,
        log_key: str | None = None,
    ) -> list[RouteSuggestion]:
        """
        Suggest routes from cache, fetching and storing via ``backend`` on a miss.

        Side effects:
            On cache miss, calls ``backend.fetch_routes``, persists returned
            routes through ``route_model.record_route``, and queues a
            ``RouteProviderLog`` entry when ``log_key`` is provided.

        Raises:
            RoutingConfigurationError: On cache miss when no ``backend`` is supplied.
        """
        cached = self.find_cached_routes(
            route_model,
            origin,
            destination,
            radius_m=radius_m,
            profile=profile,
            full_start_tolerance=full_start_tolerance,
            full_end_tolerance=full_end_tolerance,
            limit=limit,
        )
        if cached:
            return cached

        if backend is None and backend_class is not None:
            backend = self._build_backend(backend_class, **(backend_kwargs or {}))

        if backend is None:
            raise RoutingConfigurationError(
                "A routing backend is required on cache miss."
            )

        reference_id = str(uuid.uuid4())
        log_input = RouteProviderLogInput(
            provider=backend.provider_name,
            profile=profile,
            reference_id=reference_id,
            request_payload={
                "coordinates": [[origin.x, origin.y], [destination.x, destination.y]],
                "profile": profile,
                "limit": limit,
            },
        )
        log_output = RouteProviderLogOutput(status="failed")
        try:
            raw_routes = backend.fetch_routes(
                origin, destination, profile=profile, limit=limit
            )
            provider_routes = [ProviderRoute(**item) for item in raw_routes]
            log_output = RouteProviderLogOutput(
                status="succeeded",
                http_status=200,
                response_payload={
                    "route_count": len(provider_routes),
                    "routes": [
                        {
                            "distance_m": r.distance_m,
                            "duration_s": r.duration_s,
                            "provider": r.provider,
                        }
                        for r in provider_routes
                    ],
                },
            )
            return self._persist_provider_routes(
                route_model,
                provider_routes,
                origin=origin,
                destination=destination,
                profile=profile,
                expire_after_seconds=expire_after_seconds,
            )
        except Exception as exc:
            log_output = RouteProviderLogOutput(
                status="failed",
                message=str(exc)[:255],
                traceback=traceback.format_exc(),
            )
            raise
        finally:
            if log_key:
                queue_service_log(
                    service=self.service_label,
                    log_key=log_key,
                    input_data=log_input,
                    output=log_output,
                    idempotency_key=reference_id,
                )

    def slice_route_for_trip(
        self,
        route_model: type[RouteCacheModelMixin],
        route_id: UUID | str,
        origin: Point,
        destination: Point,
        *,
        radius_m: int,
        full_start_tolerance: float = 0.01,
        full_end_tolerance: float = 0.99,
    ) -> LineString:
        """
        Validate a selected cached route and return its sliced ``LineString``.

        Raises:
            RouteNotFoundError: If ``route_id`` does not exist or has expired.
            RouteMismatchError: If ``origin`` or ``destination`` is outside
                ``radius_m`` or ordered backward along the route.
        """
        exists, matched = route_model.get_active_route_with_slice(
            route_id,
            origin,
            destination,
            radius_m=radius_m,
            now=timezone.now(),
        )
        if not exists:
            raise RouteNotFoundError("Selected TransitRoute not found or expired.")
        if matched is None:
            raise RouteMismatchError(
                "Selected route does not cover the requested origin and destination in order."
            )
        return self._build_suggestion(
            matched,
            full_start_tolerance=full_start_tolerance,
            full_end_tolerance=full_end_tolerance,
        ).path


class MockRoutingService(BaseRoutingService):
    """
    Routing service selected when a tenant ``Integration`` runs in mock mode.
    """


class RoutingService(BaseRoutingService):
    """
    Resolve road-following routes through an injected cache model and backend.
    """

    MOCK_SERVICE_CLASS: type[BaseService] = MockRoutingService
