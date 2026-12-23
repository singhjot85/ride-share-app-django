"""
Model mixin defining the cache-persistence contract expected by ``RoutingService``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID

    from django.contrib.gis.geos import LineString, Point


class RouteCacheModelMixin:
    """
    Contract mixin implemented by route cache models passed to ``RoutingService``.

    Uses plain methods raising ``NotImplementedError`` (rather than ``abc.ABC``)
    so Django models can inherit this mixin without metaclass conflicts.
    """

    @classmethod
    def find_matching_routes(
        cls,
        origin: Point,
        destination: Point,
        *,
        radius_m: int,
        profile: str,
        limit: int,
        now: datetime,
    ) -> list[Any]:
        """
        Return non-expired cached route rows covering ``origin -> destination`` in order.

        Returned instances must expose ``pk``, ``path``, ``distance_m``, ``duration_s``,
        ``expires_on``, ``profile``, plus annotations ``start_frac``, ``end_frac``,
        ``sliced_geom``, and ``sliced_distance_m``.
        """
        raise NotImplementedError

    @classmethod
    def get_active_route_with_slice(
        cls,
        route_id: UUID | str,
        origin: Point,
        destination: Point,
        *,
        radius_m: int,
        now: datetime,
    ) -> tuple[bool, Any | None]:
        """
        Look up a non-expired route by ID and annotate its slice for ``origin -> destination``.

        Returns:
            tuple[bool, Any | None]: ``(exists_and_active, annotated_row_or_none)``.
        """
        raise NotImplementedError

    @classmethod
    def record_route(
        cls,
        *,
        origin: Point,
        destination: Point,
        path: LineString,
        distance_m: int,
        duration_s: int,
        provider: str,
        profile: str,
        expires_on: datetime,
    ) -> Any:
        """
        Persist a newly fetched provider route and return the created model instance.
        """
        raise NotImplementedError
