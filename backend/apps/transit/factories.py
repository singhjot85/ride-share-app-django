"""
Model factories for the Transit application.

All target models are resolved dynamically via ``apps.transit`` getters.
"""

import uuid
from datetime import timedelta
from decimal import Decimal

import factory
from core.apps.crm.factories import CustomerFactory
from django.contrib.gis.geos import LineString, Point
from django.utils import timezone

from apps.transit import (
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
from apps.transit.constants import (
    DocType,
    OrderEventRole,
    OrderReviewReason,
    OrderReviewStatus,
    OrderStatus,
    PaymentTiming,
    TripStatus,
)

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
IdempotencyKey = get_idempotency_key_model()
OrderReview = get_order_review_model()
TripStatusEvent = get_trip_status_event_model()


class TransitAddressFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating immutable PostGIS-backed TransitAddress records.
    """

    class Meta:
        model = TransitAddress

    point = factory.Sequence(
        lambda n: Point(77.2090 + n * 0.001, 28.6139 + n * 0.001, srid=4326)
    )
    address_line_1 = factory.Faker("street_address")
    address_line_2 = "Transport Nagar"
    landmark = "Near Highway Toll Plaza"
    city = "New Delhi"
    state = "Delhi"
    postal_code = "110001"
    country = "IN"
    geocoder_place_id = factory.Sequence(lambda n: f"place_{n}")


class TransitRouteFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating append-only PostGIS-backed TransitRoute cache rows.
    """

    class Meta:
        model = TransitRoute

    origin = factory.LazyFunction(lambda: Point(77.2090, 28.6139, srid=4326))
    destination = factory.LazyFunction(lambda: Point(77.5090, 28.6139, srid=4326))
    path = factory.LazyFunction(
        lambda: LineString(
            (77.2090, 28.6139),
            (77.3090, 28.6139),
            (77.4090, 28.6139),
            (77.5090, 28.6139),
            srid=4326,
        )
    )
    distance_m = 29300
    duration_s = 2400
    provider = "openrouteservice"
    profile = "driving-hgv"
    expires_on = factory.LazyFunction(lambda: timezone.now() + timedelta(days=30))


class RouteProviderLogFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating append-only RouteProviderLog entries.
    """

    class Meta:
        model = RouteProviderLog

    provider = "openrouteservice"
    profile = "driving-hgv"
    reference_id = factory.LazyFunction(lambda: str(uuid.uuid4()))
    status = "succeeded"
    http_status = 200
    request_payload = factory.LazyFunction(
        lambda: {"coordinates": [[77.2090, 28.6139], [77.5090, 28.6139]]}
    )
    response_payload = factory.LazyFunction(lambda: {"features": []})
    message = ""
    traceback = ""


class CargoCategoryFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating CargoCategory catalogue records.
    """

    class Meta:
        model = CargoCategory

    code = factory.Sequence(lambda n: f"cargo-cat-{n}")
    name = factory.Sequence(lambda n: f"Cargo Category {n}")
    is_hazardous = False
    is_perishable = False
    requires_description = False
    requires_review = False
    is_active = True


class VehicleFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating stub Vehicle records.
    """

    class Meta:
        model = Vehicle

    owner = factory.SubFactory(CustomerFactory)
    registration_number = factory.LazyFunction(
        lambda: f"DL{uuid.uuid4().hex[:8].upper()}"
    )
    make_model = "Tata Prima 4028.S"
    capacity_weight_kg = Decimal("1000.00")
    is_active = True


class TransitTripFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating driver-published TransitTrip records.
    """

    class Meta:
        model = TransitTrip

    driver = factory.SubFactory(CustomerFactory)
    vehicle = factory.SubFactory(VehicleFactory)
    origin = factory.SubFactory(TransitAddressFactory)
    destination = factory.SubFactory(TransitAddressFactory)
    path = factory.LazyFunction(
        lambda: LineString((77.2090, 28.6139), (75.7873, 26.9124), srid=4326)
    )
    departure_at = factory.LazyFunction(lambda: timezone.now() + timedelta(hours=6))
    eta = factory.LazyFunction(lambda: timezone.now() + timedelta(hours=12))
    total_weight_kg = Decimal("500.00")
    remaining_weight_kg = Decimal("500.00")
    price_per_kg = Decimal("12.50")
    max_detour_km = 5
    allows_hazardous = False
    status = TripStatus.OPEN


class TransitOrderFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating TransitOrder bookings with required snapshot fields.
    """

    class Meta:
        model = TransitOrder

    trip = factory.SubFactory(TransitTripFactory)
    shipper = factory.SubFactory(CustomerFactory)
    recipient_name = factory.Faker("name")
    recipient_phone = factory.Sequence(lambda n: f"+91987654{n:04d}")
    recipient = None
    pickup = factory.SubFactory(TransitAddressFactory)
    drop = factory.SubFactory(TransitAddressFactory)
    total_weight_kg = Decimal("50.00")
    price = Decimal("625.00")
    status = OrderStatus.REQUESTED
    payment_timing = PaymentTiming.PAY_AFTER_ACCEPT
    request_expires_at = factory.LazyFunction(
        lambda: timezone.now() + timedelta(hours=2)
    )
    pickup_otp = ""
    delivery_otp = ""
    idempotency_key = None


class TransitCargoFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating TransitCargo line items attached to a TransitOrder.
    """

    class Meta:
        model = TransitCargo

    order = factory.SubFactory(TransitOrderFactory)
    category = factory.SubFactory(CargoCategoryFactory)
    description = "Packaged commercial spare parts"
    weight_kg = Decimal("25.00")
    pieces = 2
    declared_value = Decimal("5000.00")
    currency = "INR"
    is_fragile = False
    is_hazardous = False


class CargoDocumentFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating CargoDocument attachments.
    """

    class Meta:
        model = CargoDocument

    order = factory.SubFactory(TransitOrderFactory)
    cargo = None
    file = factory.django.FileField(filename="invoice.pdf", data=b"%PDF-1.4 sample")
    doc_type = DocType.INVOICE
    name = "Commercial Invoice"
    reference_number = "INV-2026-001"
    valid_until = None
    uploaded_by = factory.SubFactory(CustomerFactory)
    is_verified = False


class OrderStatusEventFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating append-only OrderStatusEvent audit entries.
    """

    class Meta:
        model = OrderStatusEvent

    order = factory.SubFactory(TransitOrderFactory)
    from_status = ""
    to_status = OrderStatus.REQUESTED
    event = "create"
    actor = factory.SubFactory(CustomerFactory)
    role = OrderEventRole.SHIPPER
    actor_type = OrderEventRole.SHIPPER
    reason = "Order created by shipper"


class OrderReviewFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating OrderReview ops triage entries.
    """

    class Meta:
        model = OrderReview

    order = factory.SubFactory(TransitOrderFactory)
    reason = OrderReviewReason.OTHER_CATEGORY
    status = OrderReviewStatus.PENDING
    reviewer = None
    notes = ""


class TripStatusEventFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating append-only TripStatusEvent audit entries.
    """

    class Meta:
        model = TripStatusEvent

    trip = factory.SubFactory(TransitTripFactory)
    from_status = ""
    to_status = TripStatus.OPEN
    event = "create"
    actor = factory.SubFactory(CustomerFactory)
    actor_type = OrderEventRole.DRIVER
    reason = "Trip opened by driver"


class IdempotencyKeyFactory(factory.django.DjangoModelFactory):
    """
    Factory for generating IdempotencyKey replay cache records.
    """

    class Meta:
        model = IdempotencyKey

    key = factory.Sequence(lambda n: f"idem-key-{n}")
    command = "order.accept"
    response_status = 200
    response_body = factory.LazyFunction(lambda: {"status": "accepted"})
