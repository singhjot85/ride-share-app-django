"""End-to-end black-box API flow tests covering all reachable Transit trip and order states."""

import pytest
from django.contrib.gis.geos import LineString, Point

from apps.transit.factories import CargoCategoryFactory, TransitRouteFactory
from tests.e2e import steps


def _setup_open_trip(driver_client, *, reg_no: str, key_suffix: str):
    """Helper creating origin/destination addresses, route, vehicle, and an open trip via API."""
    origin_point = Point(77.2732, 28.5355, srid=4326)
    destination_point = Point(75.8473, 26.7747, srid=4326)
    origin = steps.create_address(
        driver_client,
        address_line_1="Okhla Hub",
        city="Delhi",
        state="DL",
        postal_code="110020",
        latitude=origin_point.y,
        longitude=origin_point.x,
    )
    destination = steps.create_address(
        driver_client,
        address_line_1="Sitapura Hub",
        city="Jaipur",
        state="RJ",
        postal_code="302022",
        latitude=destination_point.y,
        longitude=destination_point.x,
    )
    route = TransitRouteFactory(
        origin=origin_point,
        destination=destination_point,
        path=LineString(origin_point.coords, destination_point.coords, srid=4326),
    )
    route = TransitRouteFactory(
        origin=Point(origin["longitude"], origin["latitude"], srid=4326),
        destination=Point(destination["longitude"], destination["latitude"], srid=4326),
        path=LineString(
            (origin["longitude"], origin["latitude"]),
            (destination["longitude"], destination["latitude"]),
            srid=4326,
        ),
        distance_m=270000,
        duration_s=14400,
    )
    route = TransitRouteFactory(
        origin=Point(origin["longitude"], origin["latitude"], srid=4326),
        destination=Point(destination["longitude"], destination["latitude"], srid=4326),
        path=LineString(
            (origin["longitude"], origin["latitude"]),
            (destination["longitude"], destination["latitude"]),
            srid=4326,
        ),
        distance_m=270000,
        duration_s=14400,
    )
    vehicle = steps.create_vehicle(driver_client, registration_number=reg_no)
    trip = steps.create_trip(
        driver_client,
        vehicle_id=vehicle["id"],
        origin_id=origin["id"],
        destination_id=destination["id"],
        route_id=str(route.pk),
        idempotency_key=f"e2e-trip-{key_suffix}",
    )
    return origin, destination, vehicle, trip["data"]["trip_id"]


@pytest.mark.e2e
@pytest.mark.django_db
class TestTransitBookingDiscoveryFlow:
    """Booking search only offers trips that can carry the requested parcel."""

    def test_search_refinement_excludes_ineligible_trips(
        self, driver_client, shipper_client
    ):
        """Weight and hazardous filters hide a trip until the shipper selects eligible criteria."""
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E006", key_suffix="search"
        )

        assert (
            steps.find_trips(
                shipper_client,
                origin_id=origin["id"],
                destination_id=destination["id"],
                weight_kg="201.00",
            )
            == []
        )
        assert (
            steps.find_trips(
                shipper_client,
                origin_id=origin["id"],
                destination_id=destination["id"],
                weight_kg="50.00",
                is_hazardous="true",
            )
            == []
        )
        assert [
            trip["id"]
            for trip in steps.find_trips(
                shipper_client,
                origin_id=origin["id"],
                destination_id=destination["id"],
                weight_kg="50.00",
            )
        ] == [trip_id]

    def test_map_selected_addresses_find_nearby_trip_and_book(
        self, driver_client, shipper_client, run_on_commit
    ):
        """New pinpoint addresses find a nearby trip and become the order endpoints."""
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E007", key_suffix="pin"
        )
        pickup = steps.create_address(
            shipper_client,
            address_line_1=origin["address_line_1"],
            city=origin["city"],
            state=origin["state"],
            postal_code=origin["postal_code"],
            latitude=28.54,
            longitude=77.28,
        )
        drop = steps.create_address(
            shipper_client,
            address_line_1=destination["address_line_1"],
            city=destination["city"],
            state=destination["state"],
            postal_code=destination["postal_code"],
            latitude=26.78,
            longitude=75.85,
        )

        assert [
            trip["id"]
            for trip in steps.find_trips(
                shipper_client,
                origin_id=pickup["id"],
                destination_id=drop["id"],
                weight_kg="50.00",
            )
        ] == [trip_id]
        far_pickup = steps.create_address(
            shipper_client,
            address_line_1="Far pickup",
            city="Agra",
            state="UP",
            postal_code="282001",
            latitude=27.1767,
            longitude=78.0081,
        )
        assert (
            steps.find_trips(
                shipper_client,
                origin_id=far_pickup["id"],
                destination_id=drop["id"],
                weight_kg="50.00",
            )
            == []
        )
        with run_on_commit():
            order = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=pickup["id"],
                drop_id=drop["id"],
                idempotency_key="e2e-pin-order",
            )
        assert order["status"] == "requested"


@pytest.mark.e2e
@pytest.mark.django_db
class TestTransitOrderLifecycleFlow:
    """Happy-path trip and order lifecycle: open -> in_transit -> completed and requested -> accepted -> picked_up -> delivered."""

    def test_trip_publish_order_booking_fulfillment_and_tenant_isolation(
        self,
        driver_client,
        shipper_client,
        other_driver_client,
        other_shipper_client,
        run_on_commit,
    ):
        """
        Flow:
            Driver publishes an open trip -> Shipper discovers addresses, categories,
            an eligible trip, and its saved route -> Shipper creates a pay_after_accept order (requested)
            -> Driver accepts (accepted, receives pickup_otp) -> Driver picks up (picked_up,
            receives delivery_otp) -> Driver departs trip (in_transit) -> Driver delivers order
            (delivered) -> Driver completes trip (completed) -> Other tenant checks isolation.

        Expected:
            - Order transitions requested -> accepted -> picked_up -> delivered.
            - Trip transitions open -> in_transit -> completed.
            - Post-commit notification callbacks execute without error.
            - The trip leaves discovery after departure.
            - Cross-tenant discovery is empty; GET on route/vehicle/address and POST
              action on trip/order return 404.

        Gaps:
            - TransitTripViewSet and TransitOrderViewSet have no GET retrieve endpoints,
              so cross-tenant order isolation is verified via 404 on action endpoints.
            - Pickup is executed before trip depart because depart bounces un-picked-up
              accepted orders; there is no intermediate "arrived" trip state.
        """
        origin, destination, vehicle, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E001", key_suffix="happy"
        )
        category = CargoCategoryFactory(name="E2E Booking Cargo")

        assert [
            item["id"] for item in steps.search_addresses(shipper_client, query="Okhla")
        ] == [origin["id"]]
        assert [
            item["id"]
            for item in steps.search_addresses(shipper_client, query="Sitapura")
        ] == [destination["id"]]
        assert any(
            item["id"] == str(category.pk) and item["name"] == "E2E Booking Cargo"
            for item in steps.list_cargo_categories(shipper_client)
        )
        matches = steps.find_trips(
            shipper_client,
            origin_id=origin["id"],
            destination_id=destination["id"],
            weight_kg="50.00",
            cargo_category_id=str(category.pk),
        )
        assert [item["id"] for item in matches] == [trip_id]
        assert matches[0]["origin"]["id"] == origin["id"]
        assert matches[0]["destination"]["id"] == destination["id"]
        assert matches[0]["remaining_weight_kg"] == "200.00"
        route = steps.get_trip_route(shipper_client, trip_id=trip_id)
        assert route["type"] == "FeatureCollection"
        assert [feature["properties"]["kind"] for feature in route["features"]] == [
            "route",
            "origin",
            "destination",
        ]
        assert route["features"][0]["geometry"]["coordinates"] == [
            [origin["longitude"], origin["latitude"]],
            [destination["longitude"], destination["latitude"]],
        ]

        with run_on_commit():
            order = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-order-happy",
            )
        order_id = order["data"]["order_id"]
        assert order["status"] == "requested"

        with run_on_commit():
            accepted = steps.accept_order(
                driver_client,
                order_id=order_id,
                idempotency_key="e2e-accept-happy",
            )
        assert accepted["status"] == "accepted"
        pickup_otp = accepted["data"]["pickup_otp"]

        with run_on_commit():
            picked_up = steps.pickup_order(
                driver_client,
                order_id=order_id,
                otp_code=pickup_otp,
                idempotency_key="e2e-pickup-happy",
            )
        assert picked_up["status"] == "picked_up"
        delivery_otp = picked_up["data"]["delivery_otp"]

        with run_on_commit():
            departed = steps.depart_trip(
                driver_client,
                trip_id=trip_id,
                idempotency_key="e2e-depart-happy",
            )
        assert departed["status"] == "in_transit"
        assert (
            steps.find_trips(
                shipper_client,
                origin_id=origin["id"],
                destination_id=destination["id"],
                weight_kg="50.00",
            )
            == []
        )

        with run_on_commit():
            delivered = steps.deliver_order(
                driver_client,
                order_id=order_id,
                otp_code=delivery_otp,
                idempotency_key="e2e-deliver-happy",
            )
        assert delivered["status"] == "delivered"

        with run_on_commit():
            completed = steps.complete_trip(
                driver_client,
                trip_id=trip_id,
                idempotency_key="e2e-complete-happy",
            )
        assert completed["status"] == "completed"

        steps.assert_vehicle_hidden(other_driver_client, vehicle_id=vehicle["id"])
        steps.assert_address_hidden(other_driver_client, address_id=origin["id"])
        assert steps.search_addresses(other_shipper_client, query="Okhla") == []
        assert (
            steps.find_trips(
                other_shipper_client,
                origin_id=origin["id"],
                destination_id=destination["id"],
                weight_kg="50.00",
            )
            == []
        )
        steps.get_trip_route(other_shipper_client, trip_id=trip_id, expected_status=404)
        steps.depart_trip(
            other_driver_client,
            trip_id=trip_id,
            idempotency_key="e2e-other-depart",
            expected_status=404,
        )
        steps.accept_order(
            other_driver_client,
            order_id=order_id,
            idempotency_key="e2e-other-accept",
            expected_status=404,
        )


@pytest.mark.e2e
@pytest.mark.django_db
class TestTransitOrderRejectionAndCancellationFlow:
    """Driver rejection and shipper/driver cancellation states: requested -> rejected, requested -> cancelled, accepted -> cancelled."""

    def test_order_reject_and_cancel_from_requested_and_accepted(
        self,
        driver_client,
        shipper_client,
        other_driver_client,
        run_on_commit,
    ):
        """
        Flow:
            Driver publishes open trip (200 kg) -> Shipper places 3 orders (requested):
            1) Driver rejects Order 1 (rejected).
            2) Shipper cancels Order 2 while requested (cancelled).
            3) Driver accepts Order 3 (accepted), then Shipper cancels Order 3 (cancelled).
            4) Verify terminal orders reject further accept transitions and full 200 kg
               capacity is available for a new order.

        Expected:
            - Order 1 reaches status 'rejected'; subsequent accept fails with 409.
            - Order 2 and Order 3 reach status 'cancelled' and restore trip capacity so a
              new 200.00 kg order succeeds (201).
            - Cross-tenant accept on rejected order returns 404.

        Gaps:
            - TransitTripViewSet has no GET retrieve endpoint to read remaining_weight_kg
              directly; capacity restoration is verified by booking a full 200.00 kg order.
            - Shipper cannot cancel an order after pickup (terminal/in-transit guard);
              refund dispatch on prepaid cancellations is logged via Celery stub without
              live Razorpay gateway verification.
        """
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E002", key_suffix="rej"
        )

        # 1. Driver rejects a requested order
        with run_on_commit():
            ord1 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-ord1-rej",
            )
        ord1_id = ord1["data"]["order_id"]
        with run_on_commit():
            rejected = steps.reject_order(
                driver_client,
                order_id=ord1_id,
                idempotency_key="e2e-reject-1",
            )
        assert rejected["status"] == "rejected"
        steps.accept_order(
            driver_client,
            order_id=ord1_id,
            idempotency_key="e2e-accept-after-reject",
            expected_status=409,
        )

        # 2. Shipper cancels a requested order
        with run_on_commit():
            ord2 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-ord2-can",
            )
        ord2_id = ord2["data"]["order_id"]
        with run_on_commit():
            cancelled2 = steps.cancel_order(
                shipper_client,
                order_id=ord2_id,
                idempotency_key="e2e-cancel-2",
            )
        assert cancelled2["status"] == "cancelled"

        # 3. Shipper cancels an accepted order (capacity restored)
        with run_on_commit():
            ord3 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-ord3-acc-can",
            )
        ord3_id = ord3["data"]["order_id"]
        with run_on_commit():
            steps.accept_order(
                driver_client,
                order_id=ord3_id,
                idempotency_key="e2e-accept-3",
            )
        with run_on_commit():
            cancelled3 = steps.cancel_order(
                shipper_client,
                order_id=ord3_id,
                idempotency_key="e2e-cancel-3",
            )
        assert cancelled3["status"] == "cancelled"

        # Full 200 kg capacity is available again
        with run_on_commit():
            full_order = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                total_weight_kg="200.00",
                idempotency_key="e2e-ord4-full",
            )
        assert full_order["status"] == "requested"

        steps.accept_order(
            other_driver_client,
            order_id=ord1_id,
            idempotency_key="e2e-other-acc-rej",
            expected_status=404,
        )


@pytest.mark.e2e
@pytest.mark.django_db
class TestTransitTripDepartAndCancelCascadeFlow:
    """Trip-driven cascades: depart bounces accepted & cancels requested; cancel unwinds accepted & requested."""

    def test_trip_depart_bounces_accepted_and_cancels_requested(
        self,
        driver_client,
        shipper_client,
        run_on_commit,
    ):
        """
        Flow:
            Driver publishes open trip -> Shipper creates Order 1 (accepted by driver) and
            Order 2 (left requested) -> Driver departs trip (in_transit) -> Driver completes trip.

        Expected:
            - Depart transitions trip to 'in_transit'.
            - Un-picked-up accepted Order 1 cascades to 'bounced' (pickup rejected with 409).
            - Pending requested Order 2 cascades to 'cancelled' (accept rejected with 409).
            - Trip completes to 'completed'.

        Gaps:
            - TransitOrderViewSet has no GET retrieve endpoint to inspect bounced/cancelled
              order status directly over HTTP; cascade state is verified via 409 transition
              guards.
            - No public HTTP endpoint exists yet for ops triage of 'bounced' OrderReview
              records (OrderReview is admin-only).
        """
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E003", key_suffix="dep"
        )

        with run_on_commit():
            ord1 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-dep-ord1",
            )
        ord1_id = ord1["data"]["order_id"]
        with run_on_commit():
            accepted1 = steps.accept_order(
                driver_client,
                order_id=ord1_id,
                idempotency_key="e2e-dep-acc1",
            )
        pickup_otp1 = accepted1["data"]["pickup_otp"]

        with run_on_commit():
            ord2 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-dep-ord2",
            )
        ord2_id = ord2["data"]["order_id"]

        with run_on_commit():
            departed = steps.depart_trip(
                driver_client,
                trip_id=trip_id,
                idempotency_key="e2e-dep-depart",
            )
        assert departed["status"] == "in_transit"

        steps.pickup_order(
            driver_client,
            order_id=ord1_id,
            otp_code=pickup_otp1,
            idempotency_key="e2e-dep-pick1-after-bounce",
            expected_status=409,
        )
        steps.accept_order(
            driver_client,
            order_id=ord2_id,
            idempotency_key="e2e-dep-acc2-after-cancel",
            expected_status=409,
        )

        with run_on_commit():
            completed = steps.complete_trip(
                driver_client,
                trip_id=trip_id,
                idempotency_key="e2e-dep-complete",
            )
        assert completed["status"] == "completed"

    def test_trip_cancel_cascades_to_accepted_and_requested_orders(
        self,
        driver_client,
        shipper_client,
        run_on_commit,
    ):
        """
        Flow:
            Driver publishes open trip -> Shipper creates Order 1 (accepted) and Order 2
            (requested) -> Driver cancels trip.

        Expected:
            - Trip transitions open -> cancelled.
            - Both accepted Order 1 and requested Order 2 cascade to 'cancelled' (pickup and
              accept rejected with 409).

        Gaps:
            - TransitOrderViewSet has no GET retrieve endpoint to read cascaded order status
              directly over HTTP; cascade state is verified via 409 transition guards.
        """
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E004", key_suffix="tcan"
        )

        with run_on_commit():
            ord1 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-tcan-ord1",
            )
        ord1_id = ord1["data"]["order_id"]
        with run_on_commit():
            accepted1 = steps.accept_order(
                driver_client,
                order_id=ord1_id,
                idempotency_key="e2e-tcan-acc1",
            )
        pickup_otp1 = accepted1["data"]["pickup_otp"]

        with run_on_commit():
            ord2 = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-tcan-ord2",
            )
        ord2_id = ord2["data"]["order_id"]

        with run_on_commit():
            cancelled_trip = steps.cancel_trip(
                driver_client,
                trip_id=trip_id,
                idempotency_key="e2e-tcan-cancel",
            )
        assert cancelled_trip["status"] == "cancelled"

        steps.pickup_order(
            driver_client,
            order_id=ord1_id,
            otp_code=pickup_otp1,
            idempotency_key="e2e-tcan-pick1-after-cancel",
            expected_status=409,
        )
        steps.accept_order(
            driver_client,
            order_id=ord2_id,
            idempotency_key="e2e-tcan-acc2-after-cancel",
            expected_status=409,
        )


@pytest.mark.e2e
@pytest.mark.django_db
class TestTransitPayAtRequestFlow:
    """Pay-at-request initial state (payment_pending) and documented HTTP API gaps."""

    def test_pay_at_request_enters_payment_pending_and_blocks_accept(
        self,
        driver_client,
        shipper_client,
        run_on_commit,
    ):
        """
        Flow:
            Driver publishes open trip -> Shipper creates order with payment_timing='pay_at_request'
            -> Driver attempts to accept while order is payment_pending.

        Expected:
            - Order is created in 'payment_pending' status.
            - Driver accept is rejected (409) because payment has not been captured.

        Gaps:
            - payment_pending -> requested (PaymentService.on_webhook) has no public HTTP
              webhook endpoint yet, so webhook capture is only covered in service unit tests.
            - OrderStatus.EXPIRED (payment_pending -> expired, requested -> expired) is only
              reachable via Celery beat sweep tasks, not via an HTTP endpoint.
            - CargoDocument / OrderReview have no public HTTP endpoints yet.
        """
        origin, destination, _, trip_id = _setup_open_trip(
            driver_client, reg_no="DL01E2E005", key_suffix="pay"
        )

        with run_on_commit():
            order = steps.create_order(
                shipper_client,
                trip_id=trip_id,
                pickup_id=origin["id"],
                drop_id=destination["id"],
                idempotency_key="e2e-pay-ord",
                payment_timing="pay_at_request",
            )
        order_id = order["data"]["order_id"]
        assert order["status"] == "payment_pending"

        steps.accept_order(
            driver_client,
            order_id=order_id,
            idempotency_key="e2e-pay-acc",
            expected_status=409,
        )
