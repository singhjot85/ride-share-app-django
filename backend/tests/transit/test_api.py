"""
Integration tests for Transit DRF ViewSets (/api/transit/v1/) and Django admin actions.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from core.apps.crm import get_customer_model
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from core.utils.admin import private_admin_site
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import Client, RequestFactory
from django.utils import timezone
from rest_framework.test import APIClient

from apps.transit import (
    get_order_status_event_model,
    get_transit_order_model,
    get_transit_trip_model,
)
from apps.transit.admin import TransitOrderAdmin, TransitTripAdmin
from apps.transit.constants import (
    DefaultOrderReasons,
    DefaultTripReasons,
    OrderEventRole,
    OrderStatus,
    TripStatus,
)
from apps.transit.factories import (
    TransitOrderFactory,
    TransitTripFactory,
    VehicleFactory,
)

TransitOrder = get_transit_order_model()
TransitTrip = get_transit_trip_model()


def _create_role_customer(
    *, is_driver: bool = False, is_booker: bool = False, suffix: str = "1"
):
    user_model = get_user_model()
    user, _ = user_model.objects.get_or_create_user(
        username=f"transit_user_{suffix}",
        phone_number=f"+91990000{suffix.zfill(4)}",
    )
    user.is_driver = is_driver
    user.is_booker = is_booker
    user.save(update_fields=["is_driver", "is_booker"])
    UserCustomerAdapter().create(user)
    customer = get_customer_model().available_objects.get(user=user)
    return user, customer


@pytest.mark.django_db
class TestTransitViewSetsAPI:
    """
    Verify /api/transit/v1/ ViewSet endpoints, Idempotency-Key, and permissions.
    """

    def test_vehicle_address_and_trip_validation(self):
        """Verify address/vehicle creation, missing Idempotency-Key (400), 404, and 403."""
        driver_user, _ = _create_role_customer(is_driver=True, suffix="101")
        booker_user, _ = _create_role_customer(is_booker=True, suffix="102")

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        booker_client = APIClient()
        booker_client.force_authenticate(user=booker_user)

        orig_res = driver_client.post(
            "/api/transit/v1/addresses/",
            {
                "address_line_1": "Warehouse A",
                "city": "Delhi",
                "state": "DL",
                "postal_code": "110001",
                "latitude": 28.6139,
                "longitude": 77.2090,
            },
            format="json",
        )
        assert orig_res.status_code == 201
        origin_id = orig_res.json()["id"]

        dest_res = driver_client.post(
            "/api/transit/v1/addresses/",
            {
                "address_line_1": "Hub B",
                "city": "Jaipur",
                "state": "RJ",
                "postal_code": "302001",
                "latitude": 26.9124,
                "longitude": 75.7873,
            },
            format="json",
        )
        assert dest_res.status_code == 201
        dest_id = dest_res.json()["id"]

        veh_res = driver_client.post(
            "/api/transit/v1/vehicles/",
            {
                "registration_number": "DL01AB1234",
                "make_model": "Tata Ace Gold",
                "capacity_weight_kg": "500.00",
            },
            format="json",
        )
        assert veh_res.status_code == 201
        vehicle_id = veh_res.json()["id"]

        now = timezone.now()
        no_key_res = driver_client.post(
            "/api/transit/v1/trips/",
            {
                "vehicle_id": vehicle_id,
                "origin_id": origin_id,
                "destination_id": dest_id,
                "departure_at": (now + timedelta(hours=4)).isoformat(),
                "eta": (now + timedelta(hours=10)).isoformat(),
                "total_weight_kg": "200.00",
                "price_per_kg": "12.50",
            },
            format="json",
        )
        assert no_key_res.status_code == 400

        not_found_res = driver_client.post(
            "/api/transit/v1/trips/",
            {
                "vehicle_id": str(uuid.uuid4()),
                "origin_id": origin_id,
                "destination_id": dest_id,
                "departure_at": (now + timedelta(hours=4)).isoformat(),
                "eta": (now + timedelta(hours=10)).isoformat(),
                "total_weight_kg": "200.00",
                "price_per_kg": "12.50",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="trip-missing-veh",
        )
        assert not_found_res.status_code == 404

        forbidden_trip = booker_client.post(
            "/api/transit/v1/trips/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-trip-forbid",
        )
        assert forbidden_trip.status_code == 403

    def test_end_to_end_trip_order_lifecycle(self):
        """Create trip and order via API, then execute accept -> pickup -> deliver."""
        driver_user, driver = _create_role_customer(is_driver=True, suffix="103")
        booker_user, _ = _create_role_customer(is_booker=True, suffix="104")

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        booker_client = APIClient()
        booker_client.force_authenticate(user=booker_user)

        trip = TransitTripFactory(driver=driver)
        order_res = booker_client.post(
            "/api/transit/v1/orders/",
            {
                "trip_id": str(trip.pk),
                "pickup_id": str(trip.origin_id),
                "drop_id": str(trip.destination_id),
                "total_weight_kg": "50.00",
                "price": "625.00",
                "recipient_name": "Ramesh Verma",
                "recipient_phone": "+919876543211",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-ord-1",
        )
        assert order_res.status_code == 201
        order_id = order_res.json()["data"]["order_id"]

        acc_res = driver_client.post(
            f"/api/transit/v1/orders/{order_id}/accept/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-acc-1",
        )
        assert acc_res.status_code == 200
        pickup_otp = acc_res.json()["data"]["pickup_otp"]

        acc_replay = driver_client.post(
            f"/api/transit/v1/orders/{order_id}/accept/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-acc-1",
        )
        assert acc_replay.status_code == 200
        assert acc_replay.json()["replayed"] is True

        pick_res = driver_client.post(
            f"/api/transit/v1/orders/{order_id}/pickup/",
            {"otp_code": pickup_otp},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-pick-1",
        )
        assert pick_res.status_code == 200
        delivery_otp = pick_res.json()["data"]["delivery_otp"]

        deliv_res = driver_client.post(
            f"/api/transit/v1/orders/{order_id}/deliver/",
            {"otp_code": delivery_otp},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-deliv-1",
        )
        assert deliv_res.status_code == 200
        assert deliv_res.json()["status"] == OrderStatus.DELIVERED


@pytest.mark.django_db
class TestTransitAdminReadOnlyAndActions:
    """
    Verify major models are read-only in Django admin and actions delegate to services.
    """

    def test_order_and_trip_admin_are_readonly_and_actions_use_services(self):
        """ReadOnlyAdmin blocks add/change/delete; admin actions transition via services."""
        rf = RequestFactory()
        req = rf.post("/admin/transit/transitorder/")
        req.user, _ = _create_role_customer(is_driver=True, suffix="201")
        req.session = {}
        req._messages = FallbackStorage(req)

        order_admin = TransitOrderAdmin(TransitOrder, private_admin_site)
        trip_admin = TransitTripAdmin(TransitTrip, private_admin_site)

        assert order_admin.has_add_permission(req) is False
        assert order_admin.has_change_permission(req) is False
        assert order_admin.has_delete_permission(req) is False
        assert trip_admin.has_add_permission(req) is False
        assert trip_admin.has_change_permission(req) is False
        assert trip_admin.has_delete_permission(req) is False

        trip = TransitTripFactory(
            total_weight_kg=Decimal("100.00"),
            remaining_weight_kg=Decimal("100.00"),
        )
        order = TransitOrderFactory(trip=trip, status=OrderStatus.REQUESTED)

        order_admin.expire_selected_orders(
            req, TransitOrder.available_objects.filter(pk=order.pk)
        )
        order.refresh_from_db()
        assert order.status == OrderStatus.EXPIRED

        trip_admin.cancel_selected_trips(
            req, TransitTrip.available_objects.filter(pk=trip.pk)
        )
        trip.refresh_from_db()
        assert trip.status == TripStatus.CANCELLED


@pytest.mark.django_db
class TestVehicleAndAddressEndpoints:
    """Verify Vehicle list/retrieve scoping and TransitAddress retrieve/create/fuzzy-search."""

    def test_vehicle_list_and_retrieve_scoped_to_owner(self):
        """Drivers can list/retrieve own vehicles; querying another customer returns 403/404."""
        driver_user, driver_cust = _create_role_customer(is_driver=True, suffix="301")
        _, other_cust = _create_role_customer(is_driver=True, suffix="302")
        own_vehicle = VehicleFactory(
            owner=driver_cust, registration_number="RJ14TEST01"
        )
        other_vehicle = VehicleFactory(
            owner=other_cust, registration_number="RJ14TEST02"
        )

        client = APIClient()
        client.force_authenticate(user=driver_user)

        list_res = client.get("/api/transit/v1/vehicles/")
        assert list_res.status_code == 200
        ids = [item["id"] for item in list_res.json()]
        assert str(own_vehicle.pk) in ids
        assert str(other_vehicle.pk) not in ids

        own_filter_res = client.get(
            f"/api/transit/v1/vehicles/?customer={driver_cust.pk}"
        )
        assert own_filter_res.status_code == 200
        assert [item["id"] for item in own_filter_res.json()] == [str(own_vehicle.pk)]

        other_filter_res = client.get(
            f"/api/transit/v1/vehicles/?customer={other_cust.pk}"
        )
        assert other_filter_res.status_code == 403

        assert (
            client.get(f"/api/transit/v1/vehicles/{own_vehicle.pk}/").status_code == 200
        )
        assert (
            client.get(f"/api/transit/v1/vehicles/{other_vehicle.pk}/").status_code
            == 404
        )

    def test_address_create_retrieve_and_fuzzy_search_stub(self):
        """Authenticated users can create/retrieve TransitAddress; fuzzy-search returns 501."""
        user, _ = _create_role_customer(is_booker=True, suffix="303")
        client = APIClient()
        client.force_authenticate(user=user)

        create_res = client.post(
            "/api/transit/v1/addresses/",
            {
                "address_line_1": "Plot 10, Transport Nagar",
                "city": "Jaipur",
                "state": "Rajasthan",
                "postal_code": "302003",
                "country": "IN",
                "latitude": 26.9124,
                "longitude": 75.7873,
            },
            format="json",
        )
        assert create_res.status_code == 201
        addr_id = create_res.json()["id"]

        get_res = client.get(f"/api/transit/v1/addresses/{addr_id}/")
        assert get_res.status_code == 200
        body = get_res.json()
        assert body["city"] == "Jaipur"
        assert body["latitude"] == pytest.approx(26.9124)
        assert body["longitude"] == pytest.approx(75.7873)

        fuzzy_res = client.get("/api/transit/v1/addresses/fuzzy-search/?q=Jaipur")
        assert fuzzy_res.status_code == 501

    def test_transit_address_admin_add_renders_custom_map_widget(self):
        """Verify /admin/transit/transitaddress/add/ renders CustomTileOSMWidget without TemplateDoesNotExist."""
        admin_user, _ = get_user_model().objects.get_or_create_superuser(
            username="transit_admin_map_test",
            phone_number="+919900009999",
            password=None,
        )
        client = Client()
        client.force_login(admin_user)
        res = client.get("/admin/transit/transitaddress/add/")
        assert res.status_code == 200
        assert "tile.openstreetmap.de" in res.content.decode("utf-8")

    def test_order_accept_and_reject_autofill_actor_type_and_reason(self):
        """Verify _run_driver_reason_action auto-fills actor_type and default reason."""
        driver_user, driver = _create_role_customer(is_driver=True, suffix="401")
        booker_user, booker = _create_role_customer(is_booker=True, suffix="402")
        trip = TransitTripFactory(
            driver=driver,
            total_weight_kg=Decimal("500.00"),
            remaining_weight_kg=Decimal("500.00"),
            status=TripStatus.OPEN,
        )
        order_accept = TransitOrderFactory(
            trip=trip,
            shipper=booker,
            status=OrderStatus.REQUESTED,
        )
        order_reject = TransitOrderFactory(
            trip=trip,
            shipper=booker,
            status=OrderStatus.REQUESTED,
        )

        client = APIClient()
        client.force_authenticate(user=driver_user)

        # Even if request.data sends a spoofed actor_type or blank reason, accept auto-fills both
        acc_res = client.post(
            f"/api/transit/v1/orders/{order_accept.pk}/accept/",
            {"actor_type": "shipper", "reason": ""},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-autofill-acc-1",
        )
        assert acc_res.status_code == 200
        OrderStatusEvent = get_order_status_event_model()
        acc_event = OrderStatusEvent.available_objects.get(
            pk=acc_res.json()["event_id"]
        )
        assert acc_event.actor_type == OrderEventRole.DRIVER
        assert acc_event.reason == DefaultOrderReasons.ACCEPTED

        rej_res = client.post(
            f"/api/transit/v1/orders/{order_reject.pk}/reject/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-autofill-rej-1",
        )
        assert rej_res.status_code == 200
        rej_event = OrderStatusEvent.available_objects.get(
            pk=rej_res.json()["event_id"]
        )
        assert rej_event.actor_type == OrderEventRole.DRIVER
        assert rej_event.reason == DefaultOrderReasons.REJECTED

        dep_res = client.post(
            f"/api/transit/v1/trips/{trip.pk}/depart/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-autofill-dep-1",
        )
        assert dep_res.status_code == 200
        assert (
            trip.status_events.order_by("-created").first().reason
            == DefaultTripReasons.DEPARTED
        )

    def test_readonly_admin_pages_render_disabled_map_widget(self):
        """Verify TransitTripAdmin and referenced TransitAddressAdmin render read-only maps."""
        admin_user, _ = get_user_model().objects.get_or_create_superuser(
            username="transit_admin_ro_map_test",
            phone_number="+919900009998",
            password=None,
        )
        trip = TransitTripFactory()

        client = Client()
        client.force_login(admin_user)

        trip_res = client.get(f"/admin/transit/transittrip/{trip.pk}/change/")
        assert trip_res.status_code == 200
        trip_html = trip_res.content.decode("utf-8")
        assert "tile.openstreetmap.de" in trip_html
        assert "dj_map_wrapper" in trip_html
        assert "Delete all Features" not in trip_html

        addr_res = client.get(f"/admin/transit/transitaddress/{trip.origin_id}/change/")
        assert addr_res.status_code == 200
        addr_html = addr_res.content.decode("utf-8")
        assert "tile.openstreetmap.de" in addr_html
        assert "dj_map_wrapper" in addr_html
        assert "Delete all Features" not in addr_html
