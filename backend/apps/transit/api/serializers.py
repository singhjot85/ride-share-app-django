"""
Explicit DRF serializers for Transit API action payloads.
"""

from __future__ import annotations

import json
from decimal import Decimal

from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from apps.transit import (
    get_cargo_category_model,
    get_transit_address_model,
    get_transit_cargo_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_vehicle_model,
)
from apps.transit.constants import OrderEventRole, PaymentTiming


class OrderCreateSerializer(serializers.Serializer):
    """
    Input payload for creating a new TransitOrder booking.
    """

    trip_id = serializers.UUIDField()
    pickup_id = serializers.UUIDField()
    drop_id = serializers.UUIDField()
    total_weight_kg = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01")
    )
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    recipient_name = serializers.CharField(max_length=150)
    recipient_phone = serializers.CharField(max_length=15)
    recipient_id = serializers.UUIDField(required=False, allow_null=True)
    payment_timing = serializers.ChoiceField(
        choices=PaymentTiming.choices,
        required=False,
    )


class OrderReasonSerializer(serializers.Serializer):
    """
    Optional reason payload for order accept/reject/cancel commands.
    """

    reason = serializers.CharField(required=False, allow_blank=True, default="")
    actor_type = serializers.ChoiceField(
        choices=[OrderEventRole.SHIPPER, OrderEventRole.DRIVER],
        required=False,
    )


class OrderOTPSerializer(serializers.Serializer):
    """
    OTP verification payload for order pickup and delivery commands.
    """

    otp_code = serializers.CharField(required=False, allow_blank=True, default="")
    payment_settled = serializers.BooleanField(required=False, default=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class TripCreateSerializer(serializers.Serializer):
    """
    Input payload for publishing a new open TransitTrip.
    """

    vehicle_id = serializers.UUIDField()
    origin_id = serializers.UUIDField()
    destination_id = serializers.UUIDField()
    departure_at = serializers.DateTimeField()
    eta = serializers.DateTimeField()
    total_weight_kg = serializers.DecimalField(max_digits=8, decimal_places=2)
    price_per_kg = serializers.DecimalField(max_digits=8, decimal_places=2)
    max_detour_km = serializers.IntegerField(required=False, default=5, min_value=0)
    allows_hazardous = serializers.BooleanField(required=False, default=False)
    route_id = serializers.UUIDField()


class RouteSuggestSerializer(serializers.Serializer):
    """
    Input payload for requesting route suggestions using saved address IDs.
    """

    origin_id = serializers.UUIDField()
    destination_id = serializers.UUIDField()
    limit = serializers.IntegerField(
        required=False, default=3, min_value=1, max_value=10
    )


class CoordinateSerializer(serializers.Serializer):
    """
    WGS84 latitude/longitude coordinate pair for direct route suggestions.
    """

    latitude = serializers.FloatField(min_value=-90.0, max_value=90.0)
    longitude = serializers.FloatField(min_value=-180.0, max_value=180.0)


class RouteSuggestByCoordinatesSerializer(serializers.Serializer):
    """
    Input payload for requesting route suggestions using raw coordinates.
    """

    origin = CoordinateSerializer()
    destination = CoordinateSerializer()
    limit = serializers.IntegerField(
        required=False, default=3, min_value=1, max_value=10
    )


class RouteSuggestionSerializer(serializers.Serializer):
    """
    Read-only serializer formatting a ``RouteSuggestion`` contract as JSON.
    """

    route_id = serializers.CharField(read_only=True)
    path = serializers.SerializerMethodField()
    distance_m = serializers.IntegerField(read_only=True)
    duration_s = serializers.IntegerField(read_only=True)
    is_sliced = serializers.BooleanField(read_only=True)
    source = serializers.CharField(read_only=True)
    expires_on = serializers.DateTimeField(read_only=True)
    profile = serializers.CharField(read_only=True)

    @staticmethod
    def get_path(obj) -> dict[str, object]:
        """
        Return the route geometry as a GeoJSON LineString object.
        """
        return json.loads(obj.path.geojson)


class TripActionSerializer(serializers.Serializer):
    """
    Optional reason payload for trip depart, complete, and cancel commands.
    """

    reason = serializers.CharField(required=False, allow_blank=True, default="")


class TripSearchSerializer(serializers.Serializer):
    """Validate the filters used by shipper trip discovery."""

    origin_id = serializers.UUIDField()
    destination_id = serializers.UUIDField()
    weight_kg = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01")
    )
    cargo_category_id = serializers.UUIDField(required=False)
    is_hazardous = serializers.BooleanField(required=False, default=False)


class VehicleSerializer(serializers.ModelSerializer):
    """Read-only serializer for Vehicle retrieve and list responses."""

    class Meta:
        model = get_vehicle_model()
        fields = (
            "id",
            "owner",
            "registration_number",
            "make_model",
            "capacity_weight_kg",
            "is_active",
            "created",
            "modified",
        )
        read_only_fields = fields


class VehicleCreateSerializer(serializers.Serializer):
    """
    Input payload for registering a stub Vehicle for a driver.
    """

    registration_number = serializers.CharField(max_length=20)
    make_model = serializers.CharField(max_length=100)
    capacity_weight_kg = serializers.DecimalField(max_digits=8, decimal_places=2)


class TransitAddressSerializer(serializers.ModelSerializer):
    """Read-only serializer for TransitAddress retrieve and create responses."""

    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()

    class Meta:
        model = get_transit_address_model()
        fields = (
            "id",
            "address_line_1",
            "address_line_2",
            "city",
            "state",
            "postal_code",
            "country",
            "latitude",
            "longitude",
            "geocoder_place_id",
            "created",
            "modified",
        )
        read_only_fields = fields

    @staticmethod
    def get_latitude(obj) -> float | None:
        """Return WGS84 latitude from the GeoDjango point."""
        return obj.point.y if obj.point else None

    @staticmethod
    def get_longitude(obj) -> float | None:
        """Return WGS84 longitude from the GeoDjango point."""
        return obj.point.x if obj.point else None


class TripSummarySerializer(serializers.ModelSerializer):
    """Expose the fields needed by the shipper trip list."""

    origin = TransitAddressSerializer(read_only=True)
    destination = TransitAddressSerializer(read_only=True)
    vehicle_name = serializers.CharField(source="vehicle.make_model", read_only=True)

    class Meta:
        model = get_transit_trip_model()
        fields = (
            "id",
            "origin",
            "destination",
            "vehicle_name",
            "departure_at",
            "eta",
            "remaining_weight_kg",
            "price_per_kg",
            "allows_hazardous",
        )
        read_only_fields = fields


class DriverTripSerializer(serializers.ModelSerializer):
    """Expose the customer-history trips with nested orders (all statuses)."""

    origin = TransitAddressSerializer(read_only=True)
    destination = TransitAddressSerializer(read_only=True)
    vehicle = VehicleSerializer(read_only=True)
    orders = serializers.SerializerMethodField()

    class Meta:
        model = get_transit_trip_model()
        fields = (
            "id",
            "status",
            "origin",
            "destination",
            "vehicle",
            "orders",
            "departure_at",
            "eta",
            "total_weight_kg",
            "remaining_weight_kg",
            "price_per_kg",
            "max_detour_km",
            "allows_hazardous",
            "created",
        )
        read_only_fields = fields

    def get_orders(self, obj) -> list[dict]:
        """Orders on this trip, so one polling request returns rides + their orders.

        Shipper callers only ever see their own orders on the trip.
        """
        orders = obj.orders.select_related(
            "pickup", "drop", "shipper"
        ).prefetch_related("cargo_items__category")
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if (
            user is not None
            and getattr(user, "is_shipper", False)
            and not getattr(user, "is_driver", False)
        ):
            orders = orders.filter(shipper__user=user)
        return DriverOrderSerializer(orders, many=True).data


class OrderCargoItemSerializer(serializers.ModelSerializer):
    """Read-only cargo line item nested in the customer order list."""

    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = get_transit_cargo_model()
        fields = ("id", "category_name", "description", "weight_kg", "pieces")
        read_only_fields = fields


class DriverOrderSerializer(serializers.ModelSerializer):
    """Orders nested in the customer trip history (all statuses)."""

    pickup = TransitAddressSerializer(read_only=True)
    drop = TransitAddressSerializer(read_only=True)
    shipper_name = serializers.SerializerMethodField()
    cargo_items = OrderCargoItemSerializer(many=True, read_only=True)
    trip_id = serializers.UUIDField(source="trip.id", read_only=True)

    class Meta:
        model = get_transit_order_model()
        fields = (
            "id",
            "status",
            "trip_id",
            "pickup",
            "drop",
            "shipper_name",
            "recipient_name",
            "recipient_phone",
            "total_weight_kg",
            "price",
            "payment_timing",
            "cargo_items",
            "created",
            "request_expires_at",
            "payment_due_at",
        )
        read_only_fields = fields

    @staticmethod
    def get_shipper_name(obj) -> str:
        return obj.shipper.full_name or ""


class TripRouteFeatureSerializer(GeoFeatureModelSerializer):
    """
    Serialize a saved trip path as a GeoJSON route feature.
    """

    kind = serializers.SerializerMethodField()

    class Meta:
        model = get_transit_trip_model()
        geo_field = "path"
        id_field = False
        fields = ("path", "kind")

    @staticmethod
    def get_kind(obj) -> str:
        """
        Identify the line feature for route consumers.
        """
        return "route"


class TripEndpointFeatureSerializer(GeoFeatureModelSerializer):
    """
    Serialize a trip endpoint point as a GeoJSON marker feature.
    """

    kind = serializers.SerializerMethodField()

    class Meta:
        model = get_transit_address_model()
        geo_field = "point"
        id_field = False
        fields = ("point", "kind")

    def get_kind(self, obj) -> str:
        """
        Identify the endpoint selected by the route view.
        """
        return self.context["kind"]


class CargoCategorySerializer(serializers.ModelSerializer):
    """Expose active cargo categories for the booking form."""

    class Meta:
        model = get_cargo_category_model()
        fields = ("id", "name", "is_hazardous", "is_perishable", "requires_description")
        read_only_fields = fields


class TransitAddressCreateSerializer(serializers.Serializer):
    """
    Input payload for creating an immutable TransitAddress with coordinates.
    """

    address_line_1 = serializers.CharField(max_length=255)
    address_line_2 = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    city = serializers.CharField(max_length=100)
    state = serializers.CharField(max_length=100)
    postal_code = serializers.CharField(max_length=20)
    country = serializers.CharField(max_length=2, required=False, default="IN")
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    geocoder_place_id = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
