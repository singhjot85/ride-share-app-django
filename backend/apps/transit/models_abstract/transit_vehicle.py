from decimal import Decimal

from core.utils.models import BaseModel
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AbstractVehicle(BaseModel):
    """
    Minimal vehicle stub model to unblock TransitTrip foreign key migrations.

    Full vehicle verification and DriverProfile models live in a separate subtask.

    Relations:
        owner (ForeignKey): Optional customer who owns/operates the vehicle.
    """

    owner = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="vehicles",
        verbose_name=_("Owner"),
    )
    registration_number = models.CharField(
        max_length=32,
        unique=True,
        verbose_name=_("Registration Number"),
    )
    make_model = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name=_("Make & Model"),
    )
    capacity_weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name=_("Capacity Weight (kg)"),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Vehicle")
        verbose_name_plural = _("Vehicles")

    def __str__(self) -> str:
        return self.registration_number
