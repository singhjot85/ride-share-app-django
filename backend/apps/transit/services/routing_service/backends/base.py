"""
Abstract base interface for Transit routing provider backends.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from django.contrib.gis.geos import Point


class BaseRoutingBackend(abc.ABC):
    """
    Abstract adapter interface for external road-routing providers.

    Subclasses implement ``fetch_routes`` to return normalized route dicts
    that ``RoutingService`` converts into ``ProviderRoute`` contracts.
    """

    provider_name: str = ""

    @abc.abstractmethod
    def fetch_routes(
        self,
        origin: Point,
        destination: Point,
        *,
        profile: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Fetch one or more road-following routes between ``origin`` and ``destination``.

        Args:
            origin (Point): Starting WGS84 coordinate.
            destination (Point): Ending WGS84 coordinate.
            profile (str, optional): Provider routing profile override.
            limit (int, optional): Maximum number of route alternatives to request.

        Returns:
            list[dict[str, Any]]: Parsed route dicts with ``path``, ``distance_m``,
                ``duration_s``, and ``provider``.
        """
        raise NotImplementedError
