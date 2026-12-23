"""
Transit routing service package exposing ``RoutingService``, mixins, parsers, and registries.
"""

from apps.transit.services.routing_service.contracts import (
    ProviderRoute,
    RouteSuggestion,
)
from apps.transit.services.routing_service.exceptions import (
    RouteMismatchError,
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingError,
    RoutingProviderError,
)
from apps.transit.services.routing_service.mixins import RouteCacheModelMixin
from apps.transit.services.routing_service.parsers import (
    BaseRouteParser,
    DrivingHGVParser,
    ORSGeoJSONParser,
)
from apps.transit.services.routing_service.registry import openroute_parser_registry
from apps.transit.services.routing_service.service import (
    BaseRoutingService,
    MockRoutingService,
    RoutingService,
)

__all__ = [
    "BaseRouteParser",
    "BaseRoutingService",
    "DrivingHGVParser",
    "MockRoutingService",
    "ORSGeoJSONParser",
    "ProviderRoute",
    "RouteCacheModelMixin",
    "RouteMismatchError",
    "RouteNotFoundError",
    "RouteSuggestion",
    "RoutingConfigurationError",
    "RoutingError",
    "RoutingProviderError",
    "RoutingService",
    "openroute_parser_registry",
]
