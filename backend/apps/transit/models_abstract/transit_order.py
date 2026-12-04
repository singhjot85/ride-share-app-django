from __future__ import annotations

from core.utils.models import BaseModel
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.transit.constants import (
    OrderEventRole,
    OrderStatus,
)
from apps.transit.managers import TransitOrderManager


class AbstractTransitOrder(BaseModel):
    """
    Parcel booking request or active shipment assigned to a TransitTrip.

    Stores recipient identity (name and phone) as an immutable snapshot at
    booking time. Optional ``recipient`` links a registered customer without
    replacing or mutating the snapshot fields.

    Relations:
        trip (ForeignKey): Trip carrying the parcel (many orders per trip).
        shipper (ForeignKey): Customer sending the parcel.
        recipient (ForeignKey): Optional linked receiver customer.
        pickup (ForeignKey): Immutable pickup TransitAddress.
        drop (ForeignKey): Immutable drop TransitAddress.
        reviewed_by (ForeignKey): Optional ops reviewer customer.

    Status flow:
        Requested -> Accepted -> PickedUp -> Delivered
        Requested -> Rejected | Expired | Cancelled
        Accepted -> Cancelled
    """

    trip = models.ForeignKey(
        settings.TRANSIT_TRIP_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name=_("Trip"),
    )
    shipper = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.PROTECT,
        related_name="shipped_orders",
        verbose_name=_("Shipper"),
    )
    recipient_name = models.CharField(
        max_length=150,
        verbose_name=_("Recipient Name"),
    )
    recipient_phone = models.CharField(
        max_length=15,
        verbose_name=_("Recipient Phone"),
        help_text=_("Snapshot E.164 phone number receiving the delivery OTP."),
    )
    recipient = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_orders",
        verbose_name=_("Recipient Customer"),
    )
    pickup = models.ForeignKey(
        settings.TRANSIT_ADDRESS_MODEL,
        on_delete=models.PROTECT,
        related_name="pickup_orders",
        verbose_name=_("Pickup Address"),
    )
    drop = models.ForeignKey(
        settings.TRANSIT_ADDRESS_MODEL,
        on_delete=models.PROTECT,
        related_name="drop_orders",
        verbose_name=_("Drop Address"),
    )
    total_weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        verbose_name=_("Total Weight (kg)"),
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name=_("Agreed Price (INR)"),
    )
    status = models.CharField(
        max_length=20,
        choices=OrderStatus.choices,
        default=OrderStatus.REQUESTED,
        verbose_name=_("Status"),
    )
    hold_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Hold Expires At"),
    )
    delivery_otp = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name=_("Delivery OTP Hash"),
    )
    # TODO(core#37): Move otp_attempts tracking from DB to Redis once OTP service is extracted into a core library.
    otp_attempts = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("OTP Failed Attempts"),
    )
    idempotency_key = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        verbose_name=_("Idempotency Key"),
    )

    # TODO: TThis is a seperate workflow in itself, in future move these fields to
    # TransitOrderReview (order, reason, status, reviewed_by, reviewed_at, note)
    needs_ops_review = models.BooleanField(
        default=False,
        verbose_name=_("Needs Ops Review"),
    )
    reviewed_by = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_orders",
        verbose_name=_("Reviewed By"),
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Reviewed At"),
    )

    objects: TransitOrderManager = TransitOrderManager()

    class Meta:
        abstract = True
        verbose_name = _("Transit Order")
        verbose_name_plural = _("Transit Orders")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(status=OrderStatus.REQUESTED)
                | models.Q(hold_expires_at__isnull=False),
                name="chk_ord_req_hold_expiry",
            ),
            models.CheckConstraint(
                condition=~models.Q(recipient_name="") & ~models.Q(recipient_phone=""),
                name="chk_ord_recip_snap_req",
            ),
            models.UniqueConstraint(
                fields=["shipper", "idempotency_key"],
                condition=models.Q(idempotency_key__isnull=False),
                name="uniq_ord_shipper_idemp_key",
            ),
        ]
        indexes = [
            models.Index(
                fields=["trip", "status"],
                name="idx_order_trip_status",
            ),
            models.Index(
                fields=["shipper", "status"],
                name="idx_order_shipper_status",
            ),
            models.Index(
                fields=["recipient", "status"],
                condition=models.Q(recipient__isnull=False),
                name="idx_ord_recip_status_part",
            ),
            models.Index(
                fields=["hold_expires_at"],
                condition=models.Q(status=OrderStatus.REQUESTED),
                name="idx_order_requested_hold_exp",
            ),
            models.Index(
                fields=["needs_ops_review"],
                condition=models.Q(needs_ops_review=True, reviewed_at__isnull=True),
                name="idx_order_pending_ops_review",
            ),
        ]

    def __str__(self) -> str:
        return f"Order {self.pk} ({self.status})"

    def populate_recipient_snapshot(self) -> None:
        """
        Copy recipient name and primary phone into snapshot fields on creation
        when a linked recipient customer is selected and snapshot values are empty.
        """
        if not self.recipient_id:
            return

        if not self.recipient_name:
            self.recipient_name = getattr(self.recipient, "full_name", "") or ""

        if not self.recipient_phone:
            primary_phone = getattr(self.recipient, "primary_phone", None)
            if primary_phone and getattr(primary_phone, "phone", None):
                self.recipient_phone = str(primary_phone.phone)
            else:
                user = getattr(self.recipient, "user", None)
                if user and getattr(user, "phone_number", None):
                    self.recipient_phone = str(user.phone_number)

    def clean(self) -> None:
        """
        Ensure recipient snapshot fields are populated and valid.
        """
        if self._state.adding:
            self.populate_recipient_snapshot()
        if not (self.recipient_name or "").strip():
            raise ValidationError(
                {"recipient_name": _("Recipient name snapshot is required.")}
            )
        if not (self.recipient_phone or "").strip():
            raise ValidationError(
                {"recipient_phone": _("Recipient phone snapshot is required.")}
            )
        super().clean()

    def save(self, *args, **kwargs) -> None:
        """
        Snapshot linked recipient info before saving new orders.
        """
        if self._state.adding:
            self.populate_recipient_snapshot()
        super().save(*args, **kwargs)


class AbstractOrderStatusEvent(BaseModel):
    """
    Immutable append-only audit entry recording a TransitOrder status transition.

    Cannot be updated after creation or deleted via ORM methods.

    Relations:
        order (ForeignKey): Order whose status changed.
        actor (ForeignKey): Customer who triggered the transition, or None for system.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="events",
        verbose_name=_("Order"),
    )
    from_status = models.CharField(
        max_length=20,
        choices=OrderStatus.choices,
        blank=True,
        default="",
        verbose_name=_("From Status"),
    )
    to_status = models.CharField(
        max_length=20,
        choices=OrderStatus.choices,
        verbose_name=_("To Status"),
    )
    actor = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_status_events",
        verbose_name=_("Actor"),
    )
    role = models.CharField(
        max_length=10,
        choices=OrderEventRole.choices,
        verbose_name=_("Actor Role"),
    )
    reason = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Reason"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Order Status Event")
        verbose_name_plural = _("Order Status Events")
        ordering = ("created",)

    def __str__(self) -> str:
        source = self.from_status or "<new>"
        return f"{self.order_id}: {source} -> {self.to_status}"

    def save(self, *args, **kwargs) -> None:
        """
        Persist new audit events and reject updates to existing rows.

        Raises:
            ValidationError: If called on an existing persisted event.
        """
        if not self._state.adding:
            raise ValidationError(
                _("OrderStatusEvent records are append-only and cannot be modified.")
            )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        """
        Prevent deletion of append-only audit events.

        Raises:
            ValidationError: Always raised to enforce audit log immutability.
        """
        raise ValidationError(
            _("OrderStatusEvent records are append-only and cannot be deleted.")
        )
