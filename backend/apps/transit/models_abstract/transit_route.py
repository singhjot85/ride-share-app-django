"""
Abstract TransitRoute model storing append-only cached road-following routes.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from core.services.logging import ServiceLogModelMixin
from core.utils.models import BaseModel
from core.utils.models.base_models.log_base import BaseLogModel
from django.contrib.gis.db import models as gis_models
from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.measure import D
from django.contrib.postgres.indexes import GistIndex
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Value
from django.db.models.functions import Cast
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.transit import app_settings
from apps.transit.constants import RouteProviderLogStatus
from apps.transit.database.expressions import (
    LengthGeography,
    LineLocatePoint,
    LineSubstring,
)
from apps.transit.services.routing_service.mixins import RouteCacheModelMixin

if TYPE_CHECKING:
    from uuid import UUID

    from django.contrib.gis.geos import LineString, Point


class AbstractTransitRoute(BaseModel, RouteCacheModelMixin):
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

    @classmethod
    def _annotated_routes_qs(
        cls,
        origin: Point,
        destination: Point,
        *,
        radius_m: int,
        profile: str,
        now: datetime,
    ):
        """
        Return non-expired routes within ``radius_m`` annotated with slice fractions.
        """
        geom_path = Cast("path", GeometryField(srid=4326))
        origin_geom = Value(origin, output_field=GeometryField(srid=4326))
        dest_geom = Value(destination, output_field=GeometryField(srid=4326))

        start_expr = LineLocatePoint(geom_path, origin_geom)
        end_expr = LineLocatePoint(geom_path, dest_geom)
        sliced_expr = LineSubstring(geom_path, start_expr, end_expr)

        return (
            cls.available_objects.filter(
                expires_on__gt=now,
                profile=profile,
                path__dwithin=(origin, D(m=radius_m)),
            )
            .filter(path__dwithin=(destination, D(m=radius_m)))
            .annotate(
                start_frac=start_expr,
                end_frac=end_expr,
            )
            .filter(start_frac__lt=F("end_frac"))
            .annotate(
                sliced_geom=sliced_expr,
                sliced_distance_m=LengthGeography(sliced_expr, Value(True)),
            )
        )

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
        Return non-expired cached routes covering ``origin -> destination`` ordered by distance.
        """
        return list(
            cls._annotated_routes_qs(
                origin,
                destination,
                radius_m=radius_m,
                profile=profile,
                now=now,
            ).order_by("sliced_distance_m", "-created")[:limit]
        )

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
        Look up an active route by ID and return its directional slice annotation if matched.
        """
        base_route = cls.available_objects.filter(
            pk=route_id,
            expires_on__gt=now,
        ).first()
        if base_route is None:
            return False, None

        matched = (
            cls._annotated_routes_qs(
                origin,
                destination,
                radius_m=radius_m,
                profile=base_route.profile,
                now=now,
            )
            .filter(pk=route_id)
            .first()
        )
        return True, matched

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
        Insert a new append-only ``TransitRoute`` row for a provider-fetched route.
        """
        return cls.available_objects.create(
            origin=origin,
            destination=destination,
            path=path,
            distance_m=distance_m,
            duration_s=duration_s,
            provider=provider,
            profile=profile,
            expires_on=expires_on,
        )


class AbstractRouteProviderLog(BaseLogModel, ServiceLogModelMixin):
    """
    Append-only log of outbound routing provider requests and responses.

    Inherits ``BaseLogModel`` (``id``, ``created``, ``modified``, ``status``,
    ``status_changed``, ``reference_id``, ``message``, ``traceback``) and
    ``ServiceLogModelMixin`` for async persistence via ``queue_service_log``.
    """

    STATUS = RouteProviderLogStatus.choices
    REGISTRY_KEY = "transit.route_provider_log"

    provider = models.CharField(
        max_length=32,
        verbose_name=_("Provider"),
    )
    profile = models.CharField(
        max_length=32,
        verbose_name=_("Profile"),
    )
    request_payload = models.JSONField(
        default=dict,
        blank=True,
        verbose_name=_("Request Payload"),
    )
    response_payload = models.JSONField(
        null=True,
        blank=True,
        verbose_name=_("Response Payload"),
    )
    http_status = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name=_("HTTP Status"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Route Provider Log")
        verbose_name_plural = _("Route Provider Logs")
        indexes = [
            models.Index(
                fields=["provider", "profile", "created"],
                name="idx_rpl_prov_prof_cr",
            ),
            models.Index(
                fields=["status", "created"],
                name="idx_rpl_status_created",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        """
        Enforce append-only semantics by rejecting updates to existing rows.

        Raises:
            ValidationError: If called on an already-persisted log row.
        """
        # shortcut: workaround for core-common-django-apps#82, remove after core bump.
        if not self._state.adding:
            raise ValidationError(
                _("RouteProviderLog records are append-only and cannot be updated.")
            )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        """
        Reject deletion because RouteProviderLog rows are append-only.

        Raises:
            ValidationError: Always raised to prevent deleting provider logs.
        """
        # shortcut: workaround for core-common-django-apps#82, remove after core bump.
        raise ValidationError(
            _("RouteProviderLog records are append-only and cannot be deleted.")
        )

    def __str__(self) -> str:
        return f"RouteProviderLog {self.pk} ({self.provider}/{self.profile}, {self.status})"
