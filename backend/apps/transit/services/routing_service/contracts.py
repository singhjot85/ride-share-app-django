"""
Data contracts for the Transit routing service, provider backends, and logs.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Literal

from core.services.base import BaseServiceContract

if TYPE_CHECKING:
    from datetime import datetime

    from django.contrib.gis.geos import LineString


@dataclasses.dataclass
class ProviderRoute(BaseServiceContract):
    """
    Normalized road-following route built by ``RoutingService`` from parser dicts.
    """

    path: LineString
    distance_m: int
    duration_s: int
    provider: str


@dataclasses.dataclass
class RouteSuggestion(BaseServiceContract):
    """
    Route suggestion returned to drivers from cache or a routing backend.
    """

    route_id: str
    path: LineString
    distance_m: int
    duration_s: int
    is_sliced: bool
    source: Literal["cache", "provider"]
    expires_on: datetime
    profile: str


@dataclasses.dataclass
class RouteProviderLogInput(BaseServiceContract):
    """
    Sanitized request contract queued to ``RouteProviderLog``.
    """

    provider: str
    profile: str
    reference_id: str
    request_payload: dict[str, Any] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class RouteProviderLogOutput(BaseServiceContract):
    """
    Response/outcome contract queued to ``RouteProviderLog``.
    """

    status: str
    http_status: int | None = None
    response_payload: dict[str, Any] | None = None
    message: str | None = None
    traceback: str | None = None
