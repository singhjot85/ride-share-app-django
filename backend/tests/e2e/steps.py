"""Reusable black-box API step helpers for Transit end-to-end flow tests."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone


def create_address(
    client,
    *,
    address_line_1: str,
    city: str,
    state: str,
    postal_code: str,
    latitude: float,
    longitude: float,
):
    """Create a TransitAddress, assert 201, and return JSON payload."""
    url = reverse("transit-api:address-list")
    response = client.post(
        url,
        {
            "address_line_1": address_line_1,
            "city": city,
            "state": state,
            "postal_code": postal_code,
            "latitude": latitude,
            "longitude": longitude,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return response.json()


def search_addresses(client, *, query: str):
    """Search saved addresses through the booking API and return matching records."""
    url = reverse("transit-api:address-fuzzy-search")
    response = client.get(url, {"q": query, "local_only": "1"})
    assert response.status_code == 200, response.content
    return response.json()


def list_cargo_categories(client):
    """Read the active cargo categories offered by the booking API."""
    response = client.get(reverse("transit-api:cargo-category-list"))
    assert response.status_code == 200, response.content
    return response.json()


def find_trips(
    client, *, origin_id: str, destination_id: str, weight_kg: str, **filters
):
    """Find eligible open trips using the booking search filters."""
    response = client.get(
        reverse("transit-api:trip-list"),
        {
            "origin_id": origin_id,
            "destination_id": destination_id,
            "weight_kg": weight_kg,
            **filters,
        },
    )
    assert response.status_code == 200, response.content
    return response.json()["results"]


def get_trip_route(client, *, trip_id: str, expected_status: int = 200):
    """Read saved trip GeoJSON and assert the expected HTTP status."""
    url = reverse("transit-api:trip-route", kwargs={"pk": trip_id})
    response = client.get(url)
    assert response.status_code == expected_status, response.content
    return response.json()


def create_vehicle(
    client,
    *,
    registration_number: str = "DL01E2E001",
    make_model: str = "Tata Ace Gold",
    capacity_weight_kg: str = "500.00",
):
    """Create a Vehicle, assert 201, and return JSON payload."""
    url = reverse("transit-api:vehicle-list")
    response = client.post(
        url,
        {
            "registration_number": registration_number,
            "make_model": make_model,
            "capacity_weight_kg": capacity_weight_kg,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return response.json()


def create_trip(
    client,
    *,
    vehicle_id: str,
    origin_id: str,
    destination_id: str,
    route_id: str,
    idempotency_key: str,
    total_weight_kg: str = "200.00",
    price_per_kg: str = "12.50",
):
    """Publish a TransitTrip against a cached route, assert 201, and return JSON payload."""
    now = timezone.now()
    url = reverse("transit-api:trip-list")
    response = client.post(
        url,
        {
            "vehicle_id": vehicle_id,
            "origin_id": origin_id,
            "destination_id": destination_id,
            "route_id": route_id,
            "departure_at": (now + timedelta(hours=4)).isoformat(),
            "eta": (now + timedelta(hours=10)).isoformat(),
            "total_weight_kg": total_weight_kg,
            "price_per_kg": price_per_kg,
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == 201, response.content
    return response.json()


def depart_trip(
    client,
    *,
    trip_id: str,
    idempotency_key: str,
    reason: str = "",
    expected_status: int = 200,
):
    """Transition a trip from open to in_transit and assert expected status."""
    url = reverse("transit-api:trip-depart", kwargs={"pk": trip_id})
    payload = {"reason": reason} if reason else {}
    response = client.post(
        url,
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def complete_trip(
    client,
    *,
    trip_id: str,
    idempotency_key: str,
    reason: str = "",
    expected_status: int = 200,
):
    """Transition a trip from in_transit to completed and assert expected status."""
    url = reverse("transit-api:trip-complete", kwargs={"pk": trip_id})
    payload = {"reason": reason} if reason else {}
    response = client.post(
        url,
        payload,
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def cancel_trip(
    client,
    *,
    trip_id: str,
    idempotency_key: str,
    reason: str = "Vehicle unavailable",
    expected_status: int = 200,
):
    """Cancel a trip and cascade to open orders, asserting expected status."""
    url = reverse("transit-api:trip-cancel", kwargs={"pk": trip_id})
    response = client.post(
        url,
        {"reason": reason},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def create_order(
    client,
    *,
    trip_id: str,
    pickup_id: str,
    drop_id: str,
    idempotency_key: str,
    total_weight_kg: str = "50.00",
    price: str = "625.00",
    payment_timing: str = "pay_after_accept",
):
    """Book a TransitOrder on a trip, assert 201, and return JSON payload."""
    url = reverse("transit-api:order-list")
    response = client.post(
        url,
        {
            "trip_id": trip_id,
            "pickup_id": pickup_id,
            "drop_id": drop_id,
            "total_weight_kg": total_weight_kg,
            "price": price,
            "payment_timing": payment_timing,
            "recipient_name": "E2E Recipient",
            "recipient_phone": "+919876543299",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == 201, response.content
    return response.json()


def accept_order(
    client,
    *,
    order_id: str,
    idempotency_key: str,
    expected_status: int = 200,
):
    """Accept a requested order as the trip driver and assert expected status."""
    url = reverse("transit-api:order-accept", kwargs={"pk": order_id})
    response = client.post(
        url,
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def reject_order(
    client,
    *,
    order_id: str,
    idempotency_key: str,
    reason: str = "Incompatible parcel",
    expected_status: int = 200,
):
    """Reject a requested order as the trip driver and assert expected status."""
    url = reverse("transit-api:order-reject", kwargs={"pk": order_id})
    response = client.post(
        url,
        {"reason": reason},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def cancel_order(
    client,
    *,
    order_id: str,
    idempotency_key: str,
    reason: str = "No longer needed",
    expected_status: int = 200,
):
    """Cancel an order as shipper or driver and assert expected status."""
    url = reverse("transit-api:order-cancel", kwargs={"pk": order_id})
    response = client.post(
        url,
        {"reason": reason},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def pickup_order(
    client,
    *,
    order_id: str,
    otp_code: str,
    idempotency_key: str,
    expected_status: int = 200,
):
    """Confirm parcel pickup with OTP and assert expected status."""
    url = reverse("transit-api:order-pickup", kwargs={"pk": order_id})
    response = client.post(
        url,
        {"otp_code": otp_code},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def deliver_order(
    client,
    *,
    order_id: str,
    otp_code: str,
    idempotency_key: str,
    expected_status: int = 200,
):
    """Confirm parcel delivery with OTP and assert expected status."""
    url = reverse("transit-api:order-deliver", kwargs={"pk": order_id})
    response = client.post(
        url,
        {"otp_code": otp_code},
        format="json",
        HTTP_IDEMPOTENCY_KEY=idempotency_key,
    )
    assert response.status_code == expected_status, response.content
    return response.json()


def assert_vehicle_hidden(client, *, vehicle_id: str):
    """Assert a vehicle is invisible (404) from another tenant."""
    url = reverse("transit-api:vehicle-detail", kwargs={"pk": vehicle_id})
    response = client.get(url)
    assert response.status_code == 404, response.content


def assert_address_hidden(client, *, address_id: str):
    """Assert an address is invisible (404) from another tenant."""
    url = reverse("transit-api:address-detail", kwargs={"pk": address_id})
    response = client.get(url)
    assert response.status_code == 404, response.content
