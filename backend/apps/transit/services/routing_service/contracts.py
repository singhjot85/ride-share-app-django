"""
Data contracts for the Transit routing service and provider backends.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Literal

from core.services.base import BaseServiceContract

if TYPE_CHECKING:
    from datetime import datetime

    from django.contrib.gis.geos import LineString


@dataclasses.dataclass
class ProviderRoute(BaseServiceContract):
    """
    Normalized road-following route returned by a routing backend.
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
