from __future__ import annotations

from decimal import Decimal
from typing import Any

from core.utils.models import BaseModel
from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.transit.constants import (
    OrderEventRole,
    TripStatus,
)
from apps.transit.fsm.context import is_fsm_execution_active


class AbstractTransitTrip(BaseModel):
    """
    Scheduled freight route published by a driver with offered weight capacity.

    Relations:
        driver (ForeignKey): Customer operating the trip.
        vehicle (ForeignKey): Vehicle assigned to the trip.
        origin (ForeignKey): Immutable starting TransitAddress.
        destination (ForeignKey): Immutable ending TransitAddress (differs from origin).
        excluded_categories (ManyToMany): Cargo categories refused on this trip.

    Status flow:
        Draft -> Published -> InTransit -> Completed
        Draft / Published / InTransit -> Cancelled
    """

    driver = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.PROTECT,
        related_name="driven_trips",
        verbose_name=_("Driver"),
    )
    vehicle = models.ForeignKey(
        settings.TRANSIT_VEHICLE_MODEL,
        on_delete=models.PROTECT,
        related_name="trips",
        verbose_name=_("Vehicle"),
    )
    origin = models.ForeignKey(
        settings.TRANSIT_ADDRESS_MODEL,
        on_delete=models.PROTECT,
        related_name="trips_originating",
        verbose_name=_("Origin Address"),
    )
    destination = models.ForeignKey(
        settings.TRANSIT_ADDRESS_MODEL,
        on_delete=models.PROTECT,
        related_name="trips_terminating",
        verbose_name=_("Destination Address"),
    )
    path = gis_models.LineStringField(
        geography=True,
        srid=4326,
        null=True,
        blank=True,
        verbose_name=_("Route Path"),
    )
    departure_at = models.DateTimeField(verbose_name=_("Departure Time"))
    eta = models.DateTimeField(
        null=True, blank=True, verbose_name=_("Estimated Arrival Time")
    )
    total_weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        verbose_name=_("Total Weight Capacity (kg)"),
    )
    remaining_weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        verbose_name=_("Remaining Weight Capacity (kg)"),
    )
    price_per_kg = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name=_("Price per kg (INR)"),
    )
    max_detour_km = models.PositiveSmallIntegerField(
        default=5,
        verbose_name=_("Max Detour (km)"),
    )
    allows_hazardous = models.BooleanField(
        default=False,
        verbose_name=_("Allows Hazardous Cargo"),
    )
    excluded_categories = models.ManyToManyField(
        settings.TRANSIT_CARGO_CATEGORY_MODEL,
        blank=True,
        related_name="excluded_from_trips",
        verbose_name=_("Excluded Cargo Categories"),
    )
    status = models.CharField(
        max_length=20,
        choices=TripStatus.choices,
        default=TripStatus.OPEN,
        verbose_name=_("Status"),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._initial_status = self.status

    def save(self, *args: Any, **kwargs: Any) -> None:
        """
        Persist trip changes while blocking direct ``status`` writes outside FSMExecutor.

        Raises:
            ValidationError: If ``status`` on an existing trip is mutated outside
                ``fsm_execution_context()``.
        """
        if (
            not self._state.adding
            and self.status != self._initial_status
            and not is_fsm_execution_active()
        ):
            raise ValidationError(
                {
                    "status": _(
                        "Direct status mutation on TransitTrip is forbidden; use TripService."
                    )
                }
            )
        super().save(*args, **kwargs)
        self._initial_status = self.status

    class Meta:
        abstract = True
        verbose_name = _("Transit Trip")
        verbose_name_plural = _("Transit Trips")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(remaining_weight_kg__gte=Decimal("0.00")),
                name="chk_trip_rem_wt_non_neg",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    remaining_weight_kg__lte=models.F("total_weight_kg")
                ),
                name="chk_trip_rem_wt_le_total",
            ),
            models.CheckConstraint(
                condition=~models.Q(origin=models.F("destination")),
                name="chk_trip_origin_diff_dest",
            ),
        ]
        indexes = [
            models.Index(
                fields=["status", "departure_at"],
                name="idx_trip_status_departure",
            ),
            models.Index(
                fields=["driver"],
                name="idx_trip_driver",
            ),
        ]

    def __str__(self) -> str:
        return f"Trip {self.pk} ({self.status})"


class AbstractTripStatusEvent(BaseModel):
    """
    Append-only audit log recording every TransitTrip status transition.
    """

    trip = models.ForeignKey(
        settings.TRANSIT_TRIP_MODEL,
        on_delete=models.CASCADE,
        related_name="status_events",
        verbose_name=_("Trip"),
    )
    from_status = models.CharField(
        max_length=20,
        choices=TripStatus.choices,
        blank=True,
        default="",
        verbose_name=_("From Status"),
    )
    to_status = models.CharField(
        max_length=20,
        choices=TripStatus.choices,
        verbose_name=_("To Status"),
    )
    event = models.CharField(
        max_length=32,
        verbose_name=_("Event"),
    )
    actor = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trip_status_events",
        verbose_name=_("Actor"),
    )
    actor_type = models.CharField(
        max_length=16,
        choices=OrderEventRole.choices,
        verbose_name=_("Actor Type"),
    )
    reason = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Reason"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Trip Status Event")
        verbose_name_plural = _("Trip Status Events")
        indexes = [
            models.Index(
                fields=["trip", "created"],
                name="idx_trip_evt_trip_created",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        """
        Enforce append-only semantics by rejecting updates to existing rows.
        """
        if not self._state.adding:
            raise ValidationError(
                _("TripStatusEvent records are append-only and cannot be updated.")
            )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        """
        Enforce append-only semantics by rejecting deletion of audit records.
        """
        raise ValidationError(
            _("TripStatusEvent records are append-only and cannot be deleted.")
        )

    def __str__(self) -> str:
        return f"TripEvent {self.trip_id}: {self.from_status} -> {self.to_status}"
