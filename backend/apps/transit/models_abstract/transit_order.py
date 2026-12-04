from __future__ import annotations

from typing import Any

from core.utils.models import BaseModel
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.transit.constants import (
    OrderEventRole,
    OrderReviewReason,
    OrderReviewStatus,
    OrderStatus,
    PaymentTiming,
)
from apps.transit.fsm.context import is_fsm_execution_active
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
    payment_timing = models.CharField(
        max_length=20,
        choices=PaymentTiming.choices,
        default=PaymentTiming.PAY_AFTER_ACCEPT,
        verbose_name=_("Payment Timing"),
    )
    payment_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Payment Expires At"),
    )
    request_expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Request Expires At"),
    )
    payment_due_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Payment Due At"),
    )
    picked_up_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Picked Up At"),
    )
    delivered_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Delivered At"),
    )
    cancelled_by = models.CharField(
        max_length=16,
        choices=OrderEventRole.choices,
        blank=True,
        default="",
        verbose_name=_("Cancelled By"),
    )
    pickup_otp = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name=_("Pickup OTP Hash"),
    )
    delivery_otp = models.CharField(
        max_length=128,
        blank=True,
        default="",
        verbose_name=_("Delivery OTP Hash"),
    )
    idempotency_key = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        verbose_name=_("Idempotency Key"),
    )

    objects: TransitOrderManager = TransitOrderManager()

    class Meta:
        abstract = True
        verbose_name = _("Transit Order")
        verbose_name_plural = _("Transit Orders")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(status=OrderStatus.REQUESTED)
                | models.Q(request_expires_at__isnull=False),
                name="chk_ord_req_expiry",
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
                fields=["status", "request_expires_at"],
                name="idx_order_req_expires",
            ),
            models.Index(
                fields=["status", "payment_expires_at"],
                name="idx_order_pay_expires",
            ),
            models.Index(
                fields=["status", "payment_due_at"],
                name="idx_order_pay_due",
            ),
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._initial_status = self.status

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
        Snapshot linked recipient info before saving new orders, and block direct
        ``status`` writes on existing orders outside ``FSMExecutor``.
        """
        if (
            not self._state.adding
            and self.status != self._initial_status
            and not is_fsm_execution_active()
        ):
            raise ValidationError(
                {
                    "status": _(
                        "Direct status mutation on TransitOrder is forbidden; use OrderService."
                    )
                }
            )
        if self._state.adding:
            self.populate_recipient_snapshot()
        super().save(*args, **kwargs)
        self._initial_status = self.status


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
    event = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name=_("Event"),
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
        default=OrderEventRole.SYSTEM,
        verbose_name=_("Actor Role"),
    )
    actor_type = models.CharField(
        max_length=16,
        choices=OrderEventRole.choices,
        default=OrderEventRole.SYSTEM,
        verbose_name=_("Actor Type"),
    )
    caused_by = models.ForeignKey(
        settings.TRANSIT_TRIP_STATUS_EVENT_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="caused_order_events",
        verbose_name=_("Caused By Trip Event"),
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


class AbstractOrderReview(BaseModel):
    """
    Operations triage queue entry for bounced or other-category TransitOrders.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
        verbose_name=_("Order"),
    )
    reason = models.CharField(
        max_length=24,
        choices=OrderReviewReason.choices,
        verbose_name=_("Review Reason"),
    )
    status = models.CharField(
        max_length=16,
        choices=OrderReviewStatus.choices,
        default=OrderReviewStatus.PENDING,
        verbose_name=_("Review Status"),
    )
    reviewer = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_reviews",
        verbose_name=_("Reviewer"),
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Notes"),
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Reviewed At"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Order Review")
        verbose_name_plural = _("Order Reviews")
        indexes = [
            models.Index(
                fields=["status", "reason"],
                name="idx_ord_rev_status_reason",
            ),
        ]

    def __str__(self) -> str:
        return f"OrderReview({self.order_id}: {self.reason} [{self.status}])"


class AbstractIdempotencyKey(BaseModel):
    """
    Stored command response keyed by (key, command) for idempotent API/webhook replay.
    """

    key = models.CharField(
        max_length=64,
        verbose_name=_("Idempotency Key"),
    )
    command = models.CharField(
        max_length=64,
        verbose_name=_("Command"),
    )
    response_status = models.PositiveSmallIntegerField(
        verbose_name=_("Response Status"),
    )
    response_body = models.JSONField(
        default=dict,
        verbose_name=_("Response Body"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Idempotency Key")
        verbose_name_plural = _("Idempotency Keys")
        constraints = [
            models.UniqueConstraint(
                fields=["key", "command"],
                name="uniq_transit_idemp_key_cmd",
            ),
        ]

    def __str__(self) -> str:
        return f"IdempotencyKey({self.command}:{self.key})"
