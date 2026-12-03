"""
Django admin configuration for the Transit application.

Registers all transit models on ``private_admin_site`` and provides an
ops-review queue filter on TransitOrder.
"""

from core.utils.admin import ReadOnlyAdmin, private_admin_site
from django.contrib import admin
from django.contrib.gis import admin as gis_admin
from django.utils.translation import gettext_lazy as _

from apps.transit import (
    get_cargo_category_model,
    get_cargo_document_model,
    get_order_status_event_model,
    get_transit_address_model,
    get_transit_cargo_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_vehicle_model,
)

TransitAddress = get_transit_address_model()
CargoCategory = get_cargo_category_model()
Vehicle = get_vehicle_model()
TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()
TransitCargo = get_transit_cargo_model()
CargoDocument = get_cargo_document_model()
OrderStatusEvent = get_order_status_event_model()


class OpsReviewQueueFilter(admin.SimpleListFilter):
    """
    Admin list filter for triaging orders pending or cleared from ops review.
    """

    title = _("Ops Review Queue")
    parameter_name = "ops_review"

    def lookups(self, request, model_admin):
        return (
            ("pending", _("Needs Ops Review (Pending)")),
            ("cleared", _("Reviewed (Cleared)")),
            ("not_required", _("Review Not Required")),
        )

    def queryset(self, request, queryset):
        value = self.value()
        if value == "pending":
            return queryset.filter(needs_ops_review=True, reviewed_at__isnull=True)
        if value == "cleared":
            return queryset.filter(needs_ops_review=True, reviewed_at__isnull=False)
        if value == "not_required":
            return queryset.filter(needs_ops_review=False)
        return queryset


class TransitCargoInline(admin.TabularInline):
    """
    Inline admin for cargo line items attached to a TransitOrder.
    """

    model = TransitCargo
    extra = 0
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


class CargoDocumentInline(admin.TabularInline):
    """
    Inline admin for documents attached to a TransitOrder.
    """

    model = CargoDocument
    extra = 0
    fields = (
        "doc_type",
        "name",
        "reference_number",
        "file",
        "valid_until",
        "uploaded_by",
        "is_verified",
    )


class OrderStatusEventInline(admin.TabularInline):
    """
    Read-only inline audit trail of TransitOrder status transitions.
    """

    model = OrderStatusEvent
    extra = 0
    can_delete = False
    fields = ("from_status", "to_status", "actor", "role", "reason", "created")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(TransitAddress, site=private_admin_site)
class TransitAddressAdmin(gis_admin.GISModelAdmin):
    """
    Admin configuration for TransitAddress enforcing immutability once referenced.
    """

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

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.is_referenced():
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)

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


@admin.register(TransitTrip, site=private_admin_site)
class TransitTripAdmin(gis_admin.GISModelAdmin):
    """
    Admin configuration for driver-published TransitTrip records.
    """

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
    readonly_fields = ("created", "modified")


@admin.register(TransitOrder, site=private_admin_site)
class TransitOrderAdmin(admin.ModelAdmin):
    """
    Admin configuration for TransitOrder with ops-review queue filtering.
    """

    list_display = (
        "id",
        "trip",
        "shipper",
        "recipient_name",
        "recipient_phone",
        "status",
        "total_weight_kg",
        "price",
        "needs_ops_review",
        "reviewed_at",
        "hold_expires_at",
        "created",
    )
    list_filter = (OpsReviewQueueFilter, "status", "needs_ops_review", "created")
    search_fields = (
        "id",
        "recipient_name",
        "recipient_phone",
        "idempotency_key",
    )
    readonly_fields = ("created", "modified", "delivery_otp")
    inlines = [TransitCargoInline, CargoDocumentInline, OrderStatusEventInline]


@admin.register(TransitCargo, site=private_admin_site)
class TransitCargoAdmin(admin.ModelAdmin):
    """
    Standalone admin configuration for TransitCargo items.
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
    readonly_fields = ("created", "modified")


@admin.register(CargoDocument, site=private_admin_site)
class CargoDocumentAdmin(admin.ModelAdmin):
    """
    Admin configuration for CargoDocument uploads.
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
    readonly_fields = ("created", "modified")


@admin.register(OrderStatusEvent, site=private_admin_site)
class OrderStatusEventAdmin(ReadOnlyAdmin):
    """
    Read-only, non-deletable admin view for append-only OrderStatusEvent logs.
    """

    list_display = (
        "id",
        "order",
        "from_status",
        "to_status",
        "actor",
        "role",
        "created",
    )
    list_filter = ("role", "to_status", "created")
    search_fields = ("order__id", "reason")

    def has_delete_permission(self, request, obj=None):
        return False
