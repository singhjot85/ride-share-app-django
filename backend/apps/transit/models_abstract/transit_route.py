"""
Abstract TransitRoute model storing append-only cached road-following routes.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from core.utils.models import BaseModel
from django.contrib.gis.db import models as gis_models
from django.contrib.postgres.indexes import GistIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.transit import app_settings


class AbstractTransitRoute(BaseModel):
    """
    Append-only cached road-following route returned by a routing provider.

    Routes are never updated or deleted in place; callers filter out expired rows
    using ``expires_on__gt=timezone.now()``. ``expires_on`` defaults to
    ``timezone.now() + timedelta(seconds=app_settings.EXPIRE_ROUTE_AFTER_SECONDS)``
    when omitted on creation.

    Attributes:
        origin (PointField): Starting WGS84 coordinate of the fetched route.
        destination (PointField): Ending WGS84 coordinate of the fetched route.
        path (LineStringField): Road-following WGS84 geometry with GiST index.
        distance_m (int): Total route distance in meters.
        duration_s (int): Estimated travel duration in seconds.
        provider (str): Routing provider identifier (e.g. ``openrouteservice``).
        profile (str): Routing profile used (e.g. ``driving-hgv``).
        expires_on (datetime): Expiry timestamp after which the route is ignored.
    """

    origin = gis_models.PointField(
        geography=True,
        srid=4326,
        verbose_name=_("Origin Point"),
    )
    destination = gis_models.PointField(
        geography=True,
        srid=4326,
        verbose_name=_("Destination Point"),
    )
    path = gis_models.LineStringField(
        geography=True,
        srid=4326,
        spatial_index=False,
        verbose_name=_("Route Path"),
    )
    distance_m = models.PositiveIntegerField(
        verbose_name=_("Distance (m)"),
    )
    duration_s = models.PositiveIntegerField(
        verbose_name=_("Duration (s)"),
    )
    provider = models.CharField(
        max_length=32,
        default="openrouteservice",
        verbose_name=_("Provider"),
    )
    profile = models.CharField(
        max_length=32,
        default="driving-hgv",
        verbose_name=_("Profile"),
    )
    expires_on = models.DateTimeField(
        verbose_name=_("Expires On"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Transit Route")
        verbose_name_plural = _("Transit Routes")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(distance_m__gt=0),
                name="chk_route_dist_pos",
            ),
        ]
        indexes = [
            GistIndex(fields=["path"], name="idx_route_path_gist"),
            models.Index(
                fields=["expires_on", "profile"],
                name="idx_route_exp_profile",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        """
        Persist a new TransitRoute row while rejecting updates to existing rows.

        Side effects:
            Sets ``expires_on`` from ``app_settings.EXPIRE_ROUTE_AFTER_SECONDS``
            when omitted on creation.

        Raises:
            ValidationError: If called on an already-persisted TransitRoute row.
        """
        if not self._state.adding:
            raise ValidationError(
                _("TransitRoute records are append-only and cannot be updated.")
            )
        if self.expires_on is None:
            self.expires_on = timezone.now() + timedelta(
                seconds=app_settings.EXPIRE_ROUTE_AFTER_SECONDS
            )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        """
        Reject deletion because TransitRoute rows are append-only.

        Raises:
            ValidationError: Always raised to prevent deleting cached routes.
        """
        raise ValidationError(
            _("TransitRoute records are append-only and cannot be deleted.")
        )

    def __str__(self) -> str:
        return f"Route {self.pk} ({self.profile}, {self.distance_m}m)"
