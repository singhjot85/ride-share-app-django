"""
Django admin configuration for the Transit application.

Registers all transit models on ``private_admin_site``. Major transactional and
audit models (TransitTrip, TransitOrder, TransitCargo, CargoDocument,
OrderStatusEvent, TripStatusEvent, IdempotencyKey) are read-only and organized
with fieldsets and inlines; operational/catalog models (CargoCategory,
OrderReview, Vehicle stub, unreferenced TransitAddress) remain writeable.
"""

from core.libraries.admin_settings.deprecated.readonly import ReadOnlyAdmin
from core.libraries.admin_settings.sites import private_admin_site
from django.contrib import admin, messages
from django.contrib.gis import admin as gis_admin, forms as gis_forms
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from apps.transit import (
    app_settings,
    get_cargo_category_model,
    get_cargo_document_model,
    get_idempotency_key_model,
    get_order_review_model,
    get_order_status_event_model,
    get_route_provider_log_model,
    get_transit_address_model,
    get_transit_cargo_model,
    get_transit_order_model,
    get_transit_route_model,
    get_transit_trip_model,
    get_trip_status_event_model,
    get_vehicle_model,
)
from apps.transit.constants import OrderEventRole, OrderReviewStatus
from apps.transit.services import OrderService, TripService

TransitAddress = get_transit_address_model()
TransitRoute = get_transit_route_model()
RouteProviderLog = get_route_provider_log_model()
CargoCategory = get_cargo_category_model()
Vehicle = get_vehicle_model()
TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()
TransitCargo = get_transit_cargo_model()
CargoDocument = get_cargo_document_model()
OrderStatusEvent = get_order_status_event_model()
TripStatusEvent = get_trip_status_event_model()
OrderReview = get_order_review_model()
IdempotencyKey = get_idempotency_key_model()


class OpsReviewQueueFilter(admin.SimpleListFilter):
    """
    Admin list filter for triaging orders pending or cleared from ops review.
    """

    title = _("Ops Review Queue")
    parameter_name = "ops_review"

    def lookups(self, request, model_admin):
        return (
            ("pending", _("Needs Ops Review (Pending)")),
            ("cleared", _("Reviewed (Cleared / Rejected)")),
            ("not_required", _("Review Not Required")),
        )

    def queryset(self, request, queryset):
        value = self.value()
        if value == "pending":
            return queryset.filter(reviews__status=OrderReviewStatus.PENDING).distinct()
        if value == "cleared":
            return queryset.filter(
                reviews__status__in=[
                    OrderReviewStatus.CLEARED,
                    OrderReviewStatus.REJECTED,
                ]
            ).distinct()
        if value == "not_required":
            return queryset.filter(reviews__isnull=True)
        return queryset


class _ReadOnlyInline(admin.TabularInline):
    """
    Base read-only inline preventing add/change/delete from parent change forms.
    """

    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class TransitCargoInline(_ReadOnlyInline):
    """
    Read-only inline for cargo line items attached to a TransitOrder.
    """

    model = TransitCargo
    fields = (
        "category",
        "description",
        "weight_kg",
        "pieces",
        "declared_value",
        "currency",
        "is_fragile",
        "is_hazardous",
    )
    readonly_fields = fields


class CargoDocumentInline(_ReadOnlyInline):
    """
    Read-only inline for documents attached to a TransitOrder.
    """

    model = CargoDocument
    fields = (
        "doc_type",
        "name",
        "reference_number",
        "file",
        "valid_until",
        "uploaded_by",
        "is_verified",
    )
    readonly_fields = fields


class OrderStatusEventInline(_ReadOnlyInline):
    """
    Read-only inline audit trail of TransitOrder status transitions.
    """

    model = OrderStatusEvent
    fields = (
        "event",
        "from_status",
        "to_status",
        "actor",
        "actor_type",
        "caused_by",
        "reason",
        "created",
    )
    readonly_fields = fields


class OrderReviewInline(admin.TabularInline):
    """
    Inline ops-review triage records attached to a TransitOrder.
    """

    model = OrderReview
    extra = 0
    fields = ("reason", "status", "reviewer", "notes", "reviewed_at")


class TransitOrderInline(_ReadOnlyInline):
    """
    Read-only inline listing TransitOrders booked on a TransitTrip.
    """

    model = TransitOrder
    fields = (
        "id",
        "shipper",
        "recipient_name",
        "status",
        "payment_timing",
        "total_weight_kg",
        "price",
        "created",
    )
    readonly_fields = fields


class TripStatusEventInline(_ReadOnlyInline):
    """
    Read-only inline audit trail of TransitTrip status transitions.
    """

    model = TripStatusEvent
    fields = (
        "event",
        "from_status",
        "to_status",
        "actor",
        "actor_type",
        "reason",
        "created",
    )
    readonly_fields = fields


class CustomTileOSMWidget(gis_forms.OSMWidget):
    """OpenLayers widget using configurable XYZ raster tiles from ``app_settings``."""

    template_name = "gis/openlayers-tile.html"
    default_lon = 77.2090
    default_lat = 28.6139
    default_zoom = 5

    def get_context(self, name, value, attrs):
        """Inject ``map_tile_url`` from ``apps.transit.app_settings``."""
        context = super().get_context(name, value, attrs)
        context["map_tile_url"] = app_settings.MAP_TILE_URL
        return context


class _ReadOnlyGISMapMixin:
    """Render read-only GeoDjango geometry fields using ``CustomTileOSMWidget``."""

    @property
    def media(self):
        """Include OpenLayers widget assets even when all fields are read-only."""
        return super().media + CustomTileOSMWidget().media

    @staticmethod
    def _render_readonly_map(
        field_name: str, geom: object, obj: object, geom_type: str
    ) -> str:
        """Render a disabled ``CustomTileOSMWidget`` preview for ``geom``."""
        if not obj or not geom:
            return "-"
        widget = CustomTileOSMWidget(
            attrs={
                "id": f"id_{field_name}_{obj.pk}",
                "disabled": True,
                "geom_type": geom_type,
            }
        )
        return mark_safe(widget.render(field_name, geom))  # noqa: S308


@admin.register(TransitAddress, site=private_admin_site)
class TransitAddressAdmin(_ReadOnlyGISMapMixin, gis_admin.GISModelAdmin):
    """
    Admin configuration for TransitAddress enforcing immutability once referenced.
    """

    gis_widget = CustomTileOSMWidget

    list_display = (
        "id",
        "address_line_1",
        "city",
        "state",
        "postal_code",
        "country",
        "created",
    )
    search_fields = (
        "address_line_1",
        "address_line_2",
        "city",
        "state",
        "postal_code",
        "geocoder_place_id",
    )
    list_filter = ("country", "state", "city")
    readonly_fields = ("created", "modified")
    fieldsets = (
        (
            _("Address"),
            {
                "fields": (
                    "address_line_1",
                    "address_line_2",
                    "city",
                    "state",
                    "postal_code",
                    "country",
                )
            },
        ),
        (
            _("Geolocation"),
            {"fields": ("point", "geocoder_place_id")},
        ),
        (
            _("Audit"),
            {"fields": ("created", "modified")},
        ),
    )

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.is_referenced():
            return [*[field.name for field in self.model._meta.fields], "point_map"]
        return super().get_readonly_fields(request, obj)

    def get_fieldsets(self, request, obj=None):
        """Swap editable ``point`` for read-only ``point_map`` on referenced addresses."""
        fieldsets = super().get_fieldsets(request, obj)
        if not (obj and obj.is_referenced()):
            return fieldsets
        updated = []
        for title, opts in fieldsets:
            fields = opts.get("fields", ())
            if "point" in fields:
                opts = {
                    **opts,
                    "fields": tuple("point_map" if f == "point" else f for f in fields),
                }
            updated.append((title, opts))
        return tuple(updated)

    @admin.display(description=_("Coordinates"))
    def point_map(self, obj):
        """Render a read-only map preview for referenced TransitAddress coordinates."""
        return self._render_readonly_map(
            "point", getattr(obj, "point", None), obj, "POINT"
        )

    def has_delete_permission(self, request, obj=None):
        if obj and obj.is_referenced():
            return False
        return super().has_delete_permission(request, obj)


@admin.register(CargoCategory, site=private_admin_site)
class CargoCategoryAdmin(admin.ModelAdmin):
    """
    Admin configuration for the CargoCategory catalogue.
    """

    list_display = (
        "code",
        "name",
        "is_hazardous",
        "is_perishable",
        "requires_description",
        "requires_review",
        "is_active",
    )
    list_filter = (
        "is_hazardous",
        "is_perishable",
        "requires_description",
        "requires_review",
        "is_active",
    )
    search_fields = ("code", "name")
    readonly_fields = ("created", "modified")
    fieldsets = (
        (
            _("Category"),
            {"fields": ("code", "name", "description", "is_active")},
        ),
        (
            _("Compliance Flags"),
            {
                "fields": (
                    "is_hazardous",
                    "is_perishable",
                    "requires_description",
                    "requires_review",
                )
            },
        ),
        (_("Audit"), {"fields": ("created", "modified")}),
    )


@admin.register(Vehicle, site=private_admin_site)
class VehicleAdmin(admin.ModelAdmin):
    """
    Admin configuration for stub Vehicle records.
    """

    list_display = (
        "registration_number",
        "make_model",
        "capacity_weight_kg",
        "owner",
        "is_active",
        "created",
    )
    list_filter = ("is_active",)
    search_fields = ("registration_number", "make_model")
    readonly_fields = ("created", "modified")
    fieldsets = (
        (
            _("Vehicle"),
            {
                "fields": (
                    "owner",
                    "registration_number",
                    "make_model",
                    "capacity_weight_kg",
                    "is_active",
                )
            },
        ),
        (_("Audit"), {"fields": ("created", "modified")}),
    )


@admin.register(TransitTrip, site=private_admin_site)
class TransitTripAdmin(_ReadOnlyGISMapMixin, ReadOnlyAdmin, gis_admin.GISModelAdmin):
    """
    Read-only admin configuration for driver-published TransitTrip records.
    """

    gis_widget = CustomTileOSMWidget

    list_display = (
        "id",
        "driver",
        "vehicle",
        "origin",
        "destination",
        "status",
        "departure_at",
        "remaining_weight_kg",
        "total_weight_kg",
        "allows_hazardous",
    )
    list_filter = ("status", "allows_hazardous", "departure_at")
    search_fields = ("id", "vehicle__registration_number")
    fieldsets = (
        (
            _("Assignment & Status"),
            {"fields": ("driver", "vehicle", "status", "allows_hazardous")},
        ),
        (
            _("Route & Schedule"),
            {
                "fields": (
                    "origin",
                    "destination",
                    "route_map",
                    "departure_at",
                    "eta",
                    "max_detour_km",
                )
            },
        ),
        (
            _("Capacity & Pricing"),
            {
                "fields": (
                    "total_weight_kg",
                    "remaining_weight_kg",
                    "price_per_kg",
                    "excluded_categories",
                )
            },
        ),
        (_("Audit"), {"fields": ("created", "modified")}),
    )
    inlines = [TransitOrderInline, TripStatusEventInline]
    actions = ("cancel_selected_trips",)

    def get_readonly_fields(self, request, obj=...):
        """Include ``route_map`` alongside all model fields."""
        return [*super().get_readonly_fields(request, obj), "route_map"]

    @admin.display(description=_("Route Path"))
    def route_map(self, obj):
        """Render a read-only map preview for the trip's ``path`` LineString."""
        return self._render_readonly_map(
            "path", getattr(obj, "path", None), obj, "LINESTRING"
        )

    @admin.action(description=_("Cancel selected trips (cascade orders)"))
    def cancel_selected_trips(self, request, queryset):
        """
        Cancel selected trips via ``TripService.cancel`` without direct status writes.
        """
        cancelled = 0
        for trip in queryset:
            result = TripService.cancel(
                trip.pk,
                driver=trip.driver,
                reason="Cancelled via Django admin",
            )
            if result.success:
                cancelled += 1
        self.message_user(
            request,
            _(f"Cancelled {cancelled} of {queryset.count()} selected trip(s)."),
            level=messages.INFO,
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TransitOrder, site=private_admin_site)
class TransitOrderAdmin(ReadOnlyAdmin):
    """
    Read-only admin configuration for TransitOrder with ops-review queue filtering.
    """

    list_display = (
        "id",
        "trip",
        "shipper",
        "recipient_name",
        "recipient_phone",
        "status",
        "payment_timing",
        "total_weight_kg",
        "price",
        "request_expires_at",
        "created",
    )
    list_filter = (OpsReviewQueueFilter, "status", "payment_timing", "created")
    search_fields = (
        "id",
        "recipient_name",
        "recipient_phone",
        "idempotency_key",
    )
    fieldsets = (
        (
            _("Booking & Status"),
            {
                "fields": (
                    "trip",
                    "shipper",
                    "status",
                    "payment_timing",
                    "cancelled_by",
                    "idempotency_key",
                )
            },
        ),
        (
            _("Recipient Snapshot"),
            {"fields": ("recipient", "recipient_name", "recipient_phone")},
        ),
        (
            _("Route & Commercials"),
            {"fields": ("pickup", "drop", "total_weight_kg", "price")},
        ),
        (
            _("Deadlines & Milestones"),
            {
                "fields": (
                    "payment_expires_at",
                    "request_expires_at",
                    "payment_due_at",
                    "picked_up_at",
                    "delivered_at",
                )
            },
        ),
        (_("OTP Hashes"), {"fields": ("pickup_otp", "delivery_otp")}),
        (_("Audit"), {"fields": ("created", "modified")}),
    )
    inlines = [
        TransitCargoInline,
        CargoDocumentInline,
        OrderReviewInline,
        OrderStatusEventInline,
    ]
    actions = ("expire_selected_orders", "cancel_selected_orders")

    @admin.action(description=_("Expire selected requested orders"))
    def expire_selected_orders(self, request, queryset):
        """
        Expire selected requested orders via ``OrderService.expire_request``.
        """
        expired = 0
        for order in queryset:
            result = OrderService.expire_request(
                order.pk,
                reason="Expired via Django admin",
            )
            if result.success:
                expired += 1
        self.message_user(
            request,
            _(f"Expired {expired} of {queryset.count()} selected order(s)."),
            level=messages.INFO,
        )

    @admin.action(description=_("Cancel selected orders"))
    def cancel_selected_orders(self, request, queryset):
        """
        Cancel selected orders via ``OrderService.cancel``.
        """
        cancelled = 0
        for order in queryset:
            result = OrderService.cancel(
                order.pk,
                actor=order.shipper,
                actor_type=OrderEventRole.SHIPPER,
                reason="Cancelled via Django admin",
            )
            if result.success:
                cancelled += 1
        self.message_user(
            request,
            _(f"Cancelled {cancelled} of {queryset.count()} selected order(s)."),
            level=messages.INFO,
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TransitCargo, site=private_admin_site)
class TransitCargoAdmin(ReadOnlyAdmin):
    """
    Read-only standalone admin configuration for TransitCargo items.
    """

    list_display = (
        "id",
        "order",
        "category",
        "weight_kg",
        "pieces",
        "declared_value",
        "is_fragile",
        "is_hazardous",
        "created",
    )
    list_filter = ("category", "is_fragile", "is_hazardous")
    search_fields = ("description", "order__id")
    fieldsets = (
        (
            _("Cargo"),
            {"fields": ("order", "category", "description")},
        ),
        (
            _("Metrics & Flags"),
            {
                "fields": (
                    "weight_kg",
                    "pieces",
                    "declared_value",
                    "currency",
                    "is_fragile",
                    "is_hazardous",
                )
            },
        ),
        (_("Audit"), {"fields": ("created", "modified")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CargoDocument, site=private_admin_site)
class CargoDocumentAdmin(ReadOnlyAdmin):
    """
    Read-only admin configuration for CargoDocument uploads.
    """

    list_display = (
        "id",
        "order",
        "doc_type",
        "name",
        "reference_number",
        "uploaded_by",
        "is_verified",
        "valid_until",
        "created",
    )
    list_filter = ("doc_type", "is_verified")
    search_fields = ("name", "reference_number", "order__id")
    fieldsets = (
        (
            _("Document"),
            {
                "fields": (
                    "order",
                    "cargo",
                    "doc_type",
                    "name",
                    "reference_number",
                    "file",
                )
            },
        ),
        (
            _("Verification"),
            {"fields": ("uploaded_by", "is_verified", "valid_until")},
        ),
        (_("Audit"), {"fields": ("created", "modified")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OrderReview, site=private_admin_site)
class OrderReviewAdmin(admin.ModelAdmin):
    """
    Writeable operations triage queue for OrderReview records.
    """

    list_display = (
        "id",
        "order",
        "reason",
        "status",
        "reviewer",
        "reviewed_at",
        "created",
    )
    list_filter = ("status", "reason", "created")
    search_fields = ("order__id", "notes")
    readonly_fields = ("created", "modified")
    fieldsets = (
        (_("Review Target"), {"fields": ("order", "reason", "status")}),
        (_("Resolution"), {"fields": ("reviewer", "reviewed_at", "notes")}),
        (_("Audit"), {"fields": ("created", "modified")}),
    )


@admin.register(OrderStatusEvent, site=private_admin_site)
class OrderStatusEventAdmin(ReadOnlyAdmin):
    """
    Read-only, non-deletable admin view for append-only OrderStatusEvent logs.
    """

    list_display = (
        "id",
        "order",
        "event",
        "from_status",
        "to_status",
        "actor",
        "actor_type",
        "created",
    )
    list_filter = ("actor_type", "to_status", "created")
    search_fields = ("order__id", "event", "reason")
    fieldsets = (
        (
            _("Transition"),
            {
                "fields": (
                    "order",
                    "event",
                    "from_status",
                    "to_status",
                    "caused_by",
                    "reason",
                )
            },
        ),
        (_("Actor"), {"fields": ("actor", "actor_type", "role")}),
        (_("Audit"), {"fields": ("created", "modified")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TripStatusEvent, site=private_admin_site)
class TripStatusEventAdmin(ReadOnlyAdmin):
    """
    Read-only, non-deletable admin view for append-only TripStatusEvent logs.
    """

    list_display = (
        "id",
        "trip",
        "event",
        "from_status",
        "to_status",
        "actor",
        "actor_type",
        "created",
    )
    list_filter = ("actor_type", "to_status", "created")
    search_fields = ("trip__id", "event", "reason")
    fieldsets = (
        (
            _("Transition"),
            {"fields": ("trip", "event", "from_status", "to_status", "reason")},
        ),
        (_("Actor"), {"fields": ("actor", "actor_type")}),
        (_("Audit"), {"fields": ("created", "modified")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(IdempotencyKey, site=private_admin_site)
class IdempotencyKeyAdmin(ReadOnlyAdmin):
    """
    Read-only admin view for stored IdempotencyKey command responses.
    """

    list_display = ("id", "command", "key", "response_status", "created")
    list_filter = ("command", "response_status", "created")
    search_fields = ("key", "command")
    fieldsets = (
        (_("Key"), {"fields": ("key", "command")}),
        (_("Response"), {"fields": ("response_status", "response_body")}),
        (_("Audit"), {"fields": ("created", "modified")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TransitRoute, site=private_admin_site)
class TransitRouteAdmin(_ReadOnlyGISMapMixin, ReadOnlyAdmin, gis_admin.GISModelAdmin):
    """
    Read-only admin view for append-only cached TransitRoute records.
    """

    gis_widget = CustomTileOSMWidget

    list_display = (
        "id",
        "provider",
        "profile",
        "distance_m",
        "duration_s",
        "expires_on",
        "created",
    )
    list_filter = ("provider", "profile", "expires_on")
    search_fields = ("id", "provider", "profile")
    fieldsets = (
        (
            _("Route"),
            {
                "fields": (
                    "provider",
                    "profile",
                    "distance_m",
                    "duration_s",
                    "route_map",
                )
            },
        ),
        (_("Expiry & Audit"), {"fields": ("expires_on", "created", "modified")}),
    )

    def get_readonly_fields(self, request, obj=...):
        """Include ``route_map`` alongside all model fields."""
        return [*super().get_readonly_fields(request, obj), "route_map"]

    @admin.display(description=_("Route Path"))
    def route_map(self, obj):
        """Render a read-only map preview for the cached ``path`` LineString."""
        return self._render_readonly_map(
            "path", getattr(obj, "path", None), obj, "LINESTRING"
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RouteProviderLog, site=private_admin_site)
class RouteProviderLogAdmin(ReadOnlyAdmin):
    """
    Read-only admin view for append-only RouteProviderLog entries.
    """

    list_display = (
        "id",
        "provider",
        "profile",
        "status",
        "http_status",
        "reference_id",
        "created",
    )
    list_filter = ("provider", "profile", "status", "http_status")
    search_fields = ("id", "reference_id", "message")
    fieldsets = (
        (
            _("Call Metadata"),
            {
                "fields": (
                    "provider",
                    "profile",
                    "status",
                    "http_status",
                    "reference_id",
                )
            },
        ),
        (
            _("Payloads & Error"),
            {"fields": ("request_payload", "response_payload", "message", "traceback")},
        ),
        (_("Audit"), {"fields": ("created", "modified", "status_changed")}),
    )

    def has_delete_permission(self, request, obj=None):
        return False
