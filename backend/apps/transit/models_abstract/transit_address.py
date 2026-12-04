from __future__ import annotations

from core.utils.models import AbstractAddress, BaseModel
from django.contrib.gis.db import models as gis_models
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _


class AbstractTransitAddress(BaseModel, AbstractAddress):
    """
    Physical location used for trip origins/destinations and order pickups/drops.

    Inherits standard street/city/state/postal/country fields from
    ``core.utils.models.AbstractAddress``. Once referenced by any TransitTrip or
    TransitOrder, rows are immutable; address modifications must create a new row
    rather than updating in place.

    Attributes:
        point (PointField): Geographic coordinates (WGS84 / SRID 4326) with GiST index.
        geocoder_place_id (str): Source reference ID from the geocoder.
    """

    point = gis_models.PointField(
        geography=True,
        srid=4326,
        verbose_name=_("Coordinates"),
        help_text=_("Exact WGS84 location used by PostGIS route-matching queries."),
    )
    geocoder_place_id = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name=_("Geocoder Place ID"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Transit Address")
        verbose_name_plural = _("Transit Addresses")

    def __str__(self) -> str:
        return self.full_address or str(self.pk)

    def is_referenced(self) -> bool:
        """
        Return True if any trip or order currently points to this address.
        """
        if self._state.adding or not self.pk:
            return False

        return (
            self.trips_originating.exists()
            or self.trips_terminating.exists()
            or self.pickup_orders.exists()
            or self.drop_orders.exists()
        )

    def clean(self) -> None:
        """
        Prevent updates to addresses already referenced by trips or orders.

        Raises:
            ValidationError: If the row is already referenced and being modified.
        """
        super().clean()
        if not self._state.adding and self.is_referenced():
            raise ValidationError(
                _(
                    "Referenced TransitAddress rows are immutable. "
                    "Create a new TransitAddress row instead of updating."
                )
            )

    def save(self, *args, **kwargs) -> None:
        """
        Persist the address after verifying immutability once referenced.
        """
        if not self._state.adding and self.is_referenced():
            raise ValidationError(
                _(
                    "Referenced TransitAddress rows are immutable. "
                    "Create a new TransitAddress row instead of updating."
                )
            )
        super().save(*args, **kwargs)
