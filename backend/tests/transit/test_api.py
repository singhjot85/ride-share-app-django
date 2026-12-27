"""
Integration tests for Transit DRF ViewSets (/api/transit/v1/) and Django admin actions.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from core.apps.crm import get_customer_model
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from core.utils.admin import private_admin_site
from django.contrib.gis.geos import LineString, Point
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory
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
    CargoCategoryFactory,
    TransitAddressFactory,
    TransitOrderFactory,
    TransitTripFactory,
    VehicleFactory,
)
from apps.users.factories import UserFactory

TransitOrder = get_transit_order_model()
TransitTrip = get_transit_trip_model()


def _create_role_customer(
    *, is_driver: bool = False, is_shipper: bool = False, suffix: str = "1"
):
    user = UserFactory(
        username=f"transit_user_{suffix}",
        phone_number=f"+91990000{suffix.zfill(4)}",
        is_driver=is_driver,
        is_shipper=is_shipper,
    )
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
        shipper_user, _ = _create_role_customer(is_shipper=True, suffix="102")

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        shipper_client = APIClient()
        shipper_client.force_authenticate(user=shipper_user)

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
                "route_id": str(uuid.uuid4()),
                "departure_at": (now + timedelta(hours=4)).isoformat(),
                "eta": (now + timedelta(hours=10)).isoformat(),
                "total_weight_kg": "200.00",
                "price_per_kg": "12.50",
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY="trip-missing-veh",
        )
        assert not_found_res.status_code == 404

        forbidden_trip = shipper_client.post(
            "/api/transit/v1/trips/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="api-trip-forbid",
        )
        assert forbidden_trip.status_code == 403

    def test_end_to_end_trip_order_lifecycle(self):
        """Create trip and order via API, then execute accept -> pickup -> deliver."""
        driver_user, driver = _create_role_customer(is_driver=True, suffix="103")
        shipper_user, _ = _create_role_customer(is_shipper=True, suffix="104")

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        shipper_client = APIClient()
        shipper_client.force_authenticate(user=shipper_user)

        trip = TransitTripFactory(driver=driver)
        order_res = shipper_client.post(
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

    def test_address_create_retrieve_and_fuzzy_search(self):
        """Authenticated users can find saved addresses by city or address line."""
        user, _ = _create_role_customer(is_shipper=True, suffix="303")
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

        empty_photon = MagicMock()
        empty_photon.json.return_value = {"type": "FeatureCollection", "features": []}
        with patch(
            "apps.transit.services.photon_geocoder.requests.request",
            return_value=empty_photon,
        ):
            fuzzy_res = client.get("/api/transit/v1/addresses/fuzzy-search/?q=Jaipur")
        assert fuzzy_res.status_code == 200
        assert [item["id"] for item in fuzzy_res.json()] == [addr_id]
        assert client.get("/api/transit/v1/addresses/fuzzy-search/?q=J").json() == []

    def test_shipper_trip_discovery_route_and_category_catalogue(self):
        """Search returns eligible trips and route GeoJSON in longitude-latitude order."""
        shipper, _ = _create_role_customer(is_shipper=True, suffix="311")
        client = APIClient()
        client.force_authenticate(user=shipper)
        origin = TransitAddressFactory(
            address_line_1="Delhi pickup",
            point=Point(77.2090, 28.6139, srid=4326),
        )
        destination = TransitAddressFactory(
            address_line_1="Jaipur drop",
            point=Point(75.7873, 26.9124, srid=4326),
        )
        category = CargoCategoryFactory(name="Electronics")
        CargoCategoryFactory(name="Inactive", is_active=False)
        path = LineString(
            (77.2090, 28.6139), (76.5, 27.8), (75.7873, 26.9124), srid=4326
        )
        trip = TransitTripFactory(
            origin=origin,
            destination=destination,
            path=path,
            remaining_weight_kg=Decimal("200.00"),
        )
        TransitTripFactory(
            origin=origin,
            destination=destination,
            remaining_weight_kg=Decimal("5.00"),
        )

        categories = client.get("/api/transit/v1/cargo-categories/")
        assert categories.status_code == 200
        assert [item["id"] for item in categories.json()] == [str(category.pk)]

        response = client.get(
            "/api/transit/v1/trips/",
            {
                "origin_id": str(origin.pk),
                "destination_id": str(destination.pk),
                "weight_kg": "20",
                "cargo_category_id": str(category.pk),
            },
        )
        assert response.status_code == 200
        assert response.json()["count"] == 1
        assert [item["id"] for item in response.json()["results"]] == [str(trip.pk)]
        assert response.json()["results"][0]["origin"]["id"] == str(origin.pk)
        assert client.get("/api/transit/v1/trips/").status_code == 400

        route = client.get(f"/api/transit/v1/trips/{trip.pk}/route/")
        assert route.status_code == 200
        features = route.json()["features"]
        assert route.json()["type"] == "FeatureCollection"
        assert [feature["properties"]["kind"] for feature in features] == [
            "route",
            "origin",
            "destination",
        ]
        assert features[0]["geometry"]["coordinates"] == [
            [77.2090, 28.6139],
            [76.5, 27.8],
            [75.7873, 26.9124],
        ]
        assert features[1]["geometry"]["coordinates"] == pytest.approx(
            origin.point.coords
        )
        assert features[2]["geometry"]["coordinates"] == pytest.approx(
            destination.point.coords
        )

        driver, _ = _create_role_customer(is_driver=True, suffix="313")
        driver_client = APIClient()
        driver_client.force_authenticate(user=driver)
        assert (
            driver_client.get(f"/api/transit/v1/trips/{trip.pk}/route/").status_code
            == 403
        )

    def test_shipper_trip_search_matches_intermediate_corridor_points(self):
        """Search matches pickup/drop anywhere along the trip path in travel order."""
        shipper, _ = _create_role_customer(is_shipper=True, suffix="312")
        client = APIClient()
        client.force_authenticate(user=shipper)
        origin = TransitAddressFactory(point=Point(77.2, 28.6, srid=4326))
        destination = TransitAddressFactory(point=Point(77.6, 28.6, srid=4326))
        path = LineString((77.2, 28.6), (77.35, 28.6), (77.6, 28.6), srid=4326)
        trip = TransitTripFactory(
            origin=origin,
            destination=destination,
            path=path,
            remaining_weight_kg=Decimal("200.00"),
        )
        pickup = TransitAddressFactory(point=Point(77.35, 28.6, srid=4326))
        drop = TransitAddressFactory(point=Point(77.5, 28.6, srid=4326))
        off_corridor = TransitAddressFactory(point=Point(77.4, 29.2, srid=4326))

        def search(origin_id, destination_id):
            response = client.get(
                "/api/transit/v1/trips/",
                {
                    "origin_id": str(origin_id),
                    "destination_id": str(destination_id),
                    "weight_kg": "10",
                },
            )
            assert response.status_code == 200
            return [item["id"] for item in response.json()["results"]]

        assert search(pickup.pk, drop.pk) == [str(trip.pk)]
        assert search(pickup.pk, off_corridor.pk) == []
        assert search(drop.pk, pickup.pk) == []

    def test_trip_customer_history_for_driver_and_shipper(self):
        """GET trips/customer returns role-scoped history with nested orders."""
        _, driver = _create_role_customer(is_driver=True, suffix="315")
        _, other_driver = _create_role_customer(is_driver=True, suffix="316")
        _, shipper = _create_role_customer(is_shipper=True, suffix="317")
        _, other_shipper = _create_role_customer(is_shipper=True, suffix="321")
        mine = TransitTripFactory(driver=driver)
        TransitTripFactory(driver=other_driver)
        own_order = TransitOrderFactory(
            trip=mine, shipper=shipper, status=OrderStatus.REQUESTED
        )
        other_order = TransitOrderFactory(
            trip=mine, shipper=other_shipper, status=OrderStatus.REQUESTED
        )

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver.user)
        response = driver_client.get("/api/transit/v1/trips/customer/")
        assert response.status_code == 200
        body = response.json()
        assert [item["id"] for item in body["results"]] == [str(mine.pk)]
        assert body["results"][0]["status"] == TripStatus.OPEN
        assert body["results"][0]["vehicle"]["id"] == str(mine.vehicle_id)
        assert {item["id"] for item in body["results"][0]["orders"]} == {
            str(own_order.pk),
            str(other_order.pk),
        }

        shipper_client = APIClient()
        shipper_client.force_authenticate(user=shipper.user)
        shipper_response = shipper_client.get("/api/transit/v1/trips/customer/")
        assert shipper_response.status_code == 200
        shipper_body = shipper_response.json()
        assert [item["id"] for item in shipper_body["results"]] == [str(mine.pk)]
        assert [item["id"] for item in shipper_body["results"][0]["orders"]] == [
            str(own_order.pk)
        ]

        plain_user, _ = _create_role_customer(suffix="323")
        plain_client = APIClient()
        plain_client.force_authenticate(user=plain_user)
        assert plain_client.get("/api/transit/v1/trips/customer/").status_code == 403

    def test_trip_search_pages_keep_filters_and_order(self):
        """Page links keep proximity filters and return each eligible trip once."""
        shipper, _ = _create_role_customer(is_shipper=True, suffix="314")
        client = APIClient()
        client.force_authenticate(user=shipper)
        origin = TransitAddressFactory()
        destination = TransitAddressFactory()
        path = LineString(origin.point.coords, destination.point.coords, srid=4326)
        first = TransitTripFactory(origin=origin, destination=destination, path=path)
        second = TransitTripFactory(origin=origin, destination=destination, path=path)

        params = {
            "origin_id": str(origin.pk),
            "destination_id": str(destination.pk),
            "weight_kg": "1",
            "page_size": 1,
        }
        page_one = client.get("/api/transit/v1/trips/", params)
        assert page_one.status_code == 200
        assert page_one.json()["count"] == 2
        assert len(page_one.json()["results"]) == 1

        page_two = client.get(page_one.json()["next"])
        assert page_two.status_code == 200
        assert page_two.json()["next"] is None
        found_ids = {
            page_one.json()["results"][0]["id"],
            page_two.json()["results"][0]["id"],
        }
        assert found_ids == {
            str(first.pk),
            str(second.pk),
        }

    def test_order_accept_and_reject_autofill_actor_type_and_reason(self):
        """Verify _run_driver_reason_action auto-fills actor_type and default reason."""
        driver_user, driver = _create_role_customer(is_driver=True, suffix="401")
        shipper_user, shipper = _create_role_customer(is_shipper=True, suffix="402")
        trip = TransitTripFactory(
            driver=driver,
            total_weight_kg=Decimal("500.00"),
            remaining_weight_kg=Decimal("500.00"),
            status=TripStatus.OPEN,
        )
        order_accept = TransitOrderFactory(
            trip=trip,
            shipper=shipper,
            status=OrderStatus.REQUESTED,
        )
        order_reject = TransitOrderFactory(
            trip=trip,
            shipper=shipper,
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
