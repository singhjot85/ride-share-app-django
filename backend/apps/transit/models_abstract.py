"""
Abstract data models for the Transit application.

Defines swappable base classes for addresses, cargo categories, stub vehicles,
driver trips, parcel orders, cargo items, cargo documents, and order status
audit events using PostGIS spatial fields and dynamic customer references.
"""

from __future__ import annotations

from decimal import Decimal

from core.utils.dirtyfields import DirtyFieldsMixin
from core.utils.models import AbstractAddress, BaseModel
from django.conf import settings
from django.contrib.gis.db import models as gis_models
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.utils.translation import gettext_lazy as _

from apps.transit import app_settings
from apps.transit.constants import (
    DocType,
    OrderEventRole,
    OrderStatus,
    TripStatus,
)
from apps.transit.managers import TransitOrderManager

MIN_CARGO_DESCRIPTION_LENGTH = 10


def cargo_document_upload_path(instance: AbstractCargoDocument, filename: str) -> str:
    """
    Build tenant-scoped upload path for private cargo documents.
    """
    schema_name = getattr(connection, "schema_name", "public") or "public"
    return f"{schema_name}/transit/documents/{instance.order_id}/{filename}"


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


class AbstractCargoCategory(BaseModel):
    """
    Admin-editable catalogue of cargo classifications.

    Domain behaviour attaches to capability/compliance flags rather than hardcoded codes.
    """

    code = models.SlugField(
        max_length=50,
        unique=True,
        verbose_name=_("Category Code"),
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"))
    is_hazardous = models.BooleanField(
        default=False,
        verbose_name=_("Is Hazardous"),
        help_text=_("Category represents inherently hazardous goods."),
    )
    is_perishable = models.BooleanField(
        default=False,
        verbose_name=_("Is Perishable"),
        help_text=_("Category represents time-sensitive perishable goods."),
    )
    requires_description = models.BooleanField(
        default=False,
        verbose_name=_("Requires Description"),
        help_text=_("Shipper must supply a detailed item description."),
    )
    requires_review = models.BooleanField(
        default=False,
        verbose_name=_("Requires Ops Review"),
        help_text=_("Orders with items in this category are flagged for ops review."),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Cargo Category")
        verbose_name_plural = _("Cargo Categories")
        ordering = ("name",)

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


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
        default=TripStatus.DRAFT,
        verbose_name=_("Status"),
    )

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


class AbstractTransitOrder(DirtyFieldsMixin, BaseModel):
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

    def _validate_otp_attempts_dirty(self) -> None:
        """
        Validate ``otp_attempts`` against ``app_settings.MAX_OTP_ATTEMPTS`` when modified.
        """
        if "otp_attempts" not in self.get_dirty_fields():
            return

        max_attempts = app_settings.MAX_OTP_ATTEMPTS
        if self.otp_attempts > max_attempts:
            raise ValidationError(
                {
                    "otp_attempts": _(
                        f"OTP failed attempts cannot exceed {max_attempts}."
                    )
                }
            )

    def clean(self) -> None:
        """
        Ensure recipient snapshot fields are populated and valid, and check OTP attempts.
        """
        if self._state.adding:
            self.populate_recipient_snapshot()
        self._validate_otp_attempts_dirty()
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
        Validate dirty ``otp_attempts`` against ``MAX_OTP_ATTEMPTS`` and snapshot
        linked recipient info before saving new orders.
        """
        self._validate_otp_attempts_dirty()
        if self._state.adding:
            self.populate_recipient_snapshot()
        super().save(*args, **kwargs)


class AbstractTransitCargo(BaseModel):
    """
    Individual cargo line item belonging to a TransitOrder.

    Enforces category description requirements, trip category exclusions,
    and hazardous cargo checks, and automatically flags parent orders for ops
    review when any cargo item belongs to a ``requires_review`` category.

    Relations:
        order (ForeignKey): Parent TransitOrder.
        category (ForeignKey): CargoCategory classification.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="cargo_items",
        verbose_name=_("Order"),
    )
    category = models.ForeignKey(
        settings.TRANSIT_CARGO_CATEGORY_MODEL,
        on_delete=models.PROTECT,
        related_name="cargo_items",
        verbose_name=_("Cargo Category"),
    )
    description = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Description"),
    )
    weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        verbose_name=_("Weight (kg)"),
    )
    pieces = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Pieces"),
    )
    declared_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name=_("Declared Value (INR)"),
    )
    currency = models.CharField(
        max_length=3,
        default="INR",
        verbose_name=_("Currency"),
    )
    is_fragile = models.BooleanField(
        default=False,
        verbose_name=_("Is Fragile"),
    )
    is_hazardous = models.BooleanField(
        default=False,
        verbose_name=_("Is Hazardous"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Transit Cargo")
        verbose_name_plural = _("Transit Cargo Items")

    def __str__(self) -> str:
        return f"{self.category.name} ({self.weight_kg} kg)"

    def clean(self) -> None:
        """
        Validate category description rules and trip cargo compatibility.

        Raises:
            ValidationError:
            - Description is missing or below minimum length when ``requires_description``.
            - Category is excluded by the order's trip.
            - Item or category is hazardous while the trip disallows hazardous cargo.
        """
        super().clean()
        if self.category_id and self.category.requires_description:
            if len((self.description or "").strip()) < MIN_CARGO_DESCRIPTION_LENGTH:
                raise ValidationError(
                    {
                        "description": _(
                            f"Description must be at least {MIN_CARGO_DESCRIPTION_LENGTH} characters "
                            f"for category '{self.category.name}'."
                        )
                    }
                )

        if self.order_id and self.order.trip_id:
            trip = self.order.trip
            if (
                self.category_id
                and trip.excluded_categories.filter(pk=self.category_id).exists()
            ):
                raise ValidationError(
                    {
                        "category": _(
                            f"Category '{self.category.name}' is excluded on this trip."
                        )
                    }
                )

            item_is_hazardous = self.is_hazardous or (
                self.category_id and self.category.is_hazardous
            )
            if item_is_hazardous and not trip.allows_hazardous:
                raise ValidationError(
                    _(
                        "Hazardous cargo cannot be booked on a trip where hazardous cargo is disallowed."
                    )
                )

    def save(self, *args, **kwargs) -> None:
        """
        Validate cargo compatibility and flag the parent order for ops review if required.

        Side effects:
        - Updates ``order.needs_ops_review = True`` when the cargo category has
          ``requires_review=True``.
        """
        self.clean()
        super().save(*args, **kwargs)
        if (
            self.category_id
            and self.category.requires_review
            and self.order_id
            and not self.order.needs_ops_review
        ):
            self.order.needs_ops_review = True
            self.order.save(update_fields=["needs_ops_review"])


class AbstractCargoDocument(BaseModel):
    """
    Shipping or compliance document attached to an order or cargo item.

    Relations:
        order (ForeignKey): Parent TransitOrder.
        cargo (ForeignKey): Optional TransitCargo item described by this document.
        uploaded_by (ForeignKey): Customer who uploaded the document.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="documents",
        verbose_name=_("Order"),
    )
    cargo = models.ForeignKey(
        settings.TRANSIT_CARGO_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="documents",
        verbose_name=_("Cargo Item"),
    )
    file = models.FileField(
        upload_to=cargo_document_upload_path,
        verbose_name=_("Document File"),
    )
    doc_type = models.CharField(
        max_length=20,
        choices=DocType.choices,
        verbose_name=_("Document Type"),
    )
    name = models.CharField(
        max_length=255,
        verbose_name=_("Display Name"),
    )
    reference_number = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name=_("Reference Number"),
    )
    valid_until = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Valid Until"),
    )
    uploaded_by = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_cargo_documents",
        verbose_name=_("Uploaded By"),
    )
    is_verified = models.BooleanField(
        default=False,
        verbose_name=_("Is Verified"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Cargo Document")
        verbose_name_plural = _("Cargo Documents")

    def __str__(self) -> str:
        return f"{self.name} ({self.get_doc_type_display()})"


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
