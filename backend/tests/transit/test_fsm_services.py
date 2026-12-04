"""
Comprehensive unit and integration tests for Transit FSM, OrderService, TripService,
PaymentService, ClassRegistry hooks, and Celery timeout sweeps.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from core.apps.crm.factories import CustomerFactory
from django.core.cache import cache
from django.utils import timezone

from apps.transit import (
    get_order_review_model,
    get_order_status_event_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_trip_status_event_model,
)
from apps.transit.constants import (
    OrderEventRole,
    OrderReviewReason,
    OrderReviewStatus,
    OrderStatus,
    PaymentTiming,
    TripStatus,
)
from apps.transit.factories import (
    OrderReviewFactory,
    TransitAddressFactory,
    TransitOrderFactory,
    TransitTripFactory,
    VehicleFactory,
)
from apps.transit.fsm.hooks import hook_registry, run_post_commit_hook
from apps.transit.fsm.types import ReasonCode
from apps.transit.services import OrderService, PaymentService, TripService
from apps.transit.tasks import (
    sweep_payment_overdue_task,
    sweep_payment_timeouts_task,
    sweep_request_timeouts_task,
)

TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()
OrderStatusEvent = get_order_status_event_model()
TripStatusEvent = get_trip_status_event_model()
OrderReview = get_order_review_model()


@pytest.mark.django_db
class TestOrderAndTripLifecycleFSM:
    """
    Verify all Order and Trip FSM transitions, guards, actors, capacity, and OTPs.
    """

    def test_order_accept_replay_and_otp_pickup(self):
        """Trip create -> Order create -> accept (with replay) -> pickup OTP guard."""
        driver = CustomerFactory()
        shipper = CustomerFactory()
        vehicle = VehicleFactory(owner=driver)
        origin = TransitAddressFactory()
        destination = TransitAddressFactory()
        now = timezone.now()

        trip_res = TripService.create(
            driver=driver,
            vehicle=vehicle,
            origin=origin,
            destination=destination,
            departure_at=now + timedelta(hours=4),
            eta=now + timedelta(hours=10),
            total_weight_kg=Decimal("100.00"),
            price_per_kg=Decimal("15.00"),
            path=TransitTripFactory.path.evaluate(None, None, False),
            idempotency_key="trip-create-1",
        )
        assert trip_res.success is True
        trip = TransitTrip.available_objects.get(pk=trip_res.data["trip_id"])

        order_res = OrderService.create(
            trip_id=trip.pk,
            shipper=shipper,
            pickup=origin,
            drop=destination,
            total_weight_kg=Decimal("40.00"),
            price=Decimal("600.00"),
            recipient_name="Amit Patel",
            recipient_phone="+919876543210",
            payment_timing=PaymentTiming.PAY_AFTER_ACCEPT,
            idempotency_key="ord-create-1",
        )
        assert order_res.success is True
        order_id = order_res.data["order_id"]

        acc_res = OrderService.accept(
            order_id, driver=driver, idempotency_key="ord-accept-1"
        )
        assert acc_res.success is True
        pickup_otp = acc_res.data["pickup_otp"]
        trip.refresh_from_db()
        assert trip.remaining_weight_kg == Decimal("60.00")

        replay_res = OrderService.accept(
            order_id, driver=driver, idempotency_key="ord-accept-1"
        )
        assert replay_res.replayed is True
        trip.refresh_from_db()
        assert trip.remaining_weight_kg == Decimal("60.00")

        bad_pickup = OrderService.pickup(order_id, driver=driver, otp_code="000000")
        assert bad_pickup.reason_code == ReasonCode.guard_failed("invalid_pickup_otp")

        pickup_res = OrderService.pickup(order_id, driver=driver, otp_code=pickup_otp)
        assert pickup_res.success is True
        assert pickup_res.status == OrderStatus.PICKED_UP

    def test_trip_depart_deliver_and_complete_lifecycle(self):
        """Trip depart -> orders_in_flight guard -> deliver -> trip complete + audit."""
        trip = TransitTripFactory(
            total_weight_kg=Decimal("100.00"),
            remaining_weight_kg=Decimal("100.00"),
        )
        order = TransitOrderFactory(trip=trip, status=OrderStatus.REQUESTED)
        acc_res = OrderService.accept(order.pk, driver=trip.driver)
        pick_res = OrderService.pickup(
            order.pk, driver=trip.driver, otp_code=acc_res.data["pickup_otp"]
        )
        delivery_otp = pick_res.data["delivery_otp"]

        assert (
            TripService.depart(trip.pk, driver=trip.driver).status
            == TripStatus.IN_TRANSIT
        )

        comp_blocked = TripService.complete(trip.pk, driver=trip.driver)
        assert comp_blocked.reason_code == ReasonCode.guard_failed("orders_in_flight")

        deliv_res = OrderService.deliver(
            order.pk, driver=trip.driver, otp_code=delivery_otp
        )
        assert deliv_res.status == OrderStatus.DELIVERED

        comp_ok = TripService.complete(trip.pk, driver=trip.driver)
        assert comp_ok.status == TripStatus.COMPLETED

        events = list(
            OrderStatusEvent.available_objects.filter(order_id=order.pk)
            .order_by("created")
            .values_list("to_status", flat=True)
        )
        assert events == [
            OrderStatus.ACCEPTED,
            OrderStatus.PICKED_UP,
            OrderStatus.DELIVERED,
        ]

    def test_guards_and_actor_authorization_failures(self):
        """Verify wrong_actor, invalid_source_state, ops_review, and capacity guards."""
        trip = TransitTripFactory(
            total_weight_kg=Decimal("50.00"),
            remaining_weight_kg=Decimal("20.00"),
        )
        stranger = CustomerFactory()
        order = TransitOrderFactory(
            trip=trip,
            total_weight_kg=Decimal("30.00"),
            status=OrderStatus.REQUESTED,
        )

        # Wrong actor
        wrong = OrderService.accept(order.pk, driver=stranger)
        assert wrong.success is False
        assert wrong.reason_code == ReasonCode.WRONG_ACTOR

        # Insufficient capacity
        cap_fail = OrderService.accept(order.pk, driver=trip.driver)
        assert cap_fail.success is False
        assert cap_fail.reason_code == ReasonCode.guard_failed("insufficient_capacity")

        # Pending OrderReview blocks acceptance
        small_order = TransitOrderFactory(
            trip=trip,
            total_weight_kg=Decimal("10.00"),
            status=OrderStatus.REQUESTED,
        )
        review = OrderReviewFactory(
            order=small_order,
            reason=OrderReviewReason.OTHER_CATEGORY,
            status=OrderReviewStatus.PENDING,
        )
        rev_fail = OrderService.accept(small_order.pk, driver=trip.driver)
        assert rev_fail.success is False
        assert rev_fail.reason_code == ReasonCode.guard_failed("pending_ops_review")

        # Clearing review unblocks accept
        review.status = OrderReviewStatus.CLEARED
        review.save(update_fields=["status"])
        assert OrderService.accept(small_order.pk, driver=trip.driver).success is True

        # Invalid source state
        assert (
            OrderService.accept(small_order.pk, driver=trip.driver).reason_code
            == ReasonCode.INVALID_SOURCE_STATE
        )

        # Payment not settled blocks pickup
        unsettled = OrderService.pickup(
            small_order.pk, driver=trip.driver, payment_settled=False
        )
        assert unsettled.success is False
        assert unsettled.reason_code == ReasonCode.guard_failed("payment_not_settled")

    def test_trip_depart_and_cancel_cascades(self):
        """Trip depart bounces accepted orders; trip cancel unwinds requested & accepted."""
        trip = TransitTripFactory(
            total_weight_kg=Decimal("100.00"),
            remaining_weight_kg=Decimal("100.00"),
        )
        accepted_ord = TransitOrderFactory(
            trip=trip,
            total_weight_kg=Decimal("30.00"),
            status=OrderStatus.REQUESTED,
            payment_timing=PaymentTiming.PAY_AT_REQUEST,
        )
        assert OrderService.accept(accepted_ord.pk, driver=trip.driver).success is True
        requested_ord = TransitOrderFactory(
            trip=trip,
            total_weight_kg=Decimal("20.00"),
            status=OrderStatus.REQUESTED,
        )

        with patch("apps.transit.fsm.tables.queue_task") as mock_queue:
            depart_res = TripService.depart(trip.pk, driver=trip.driver)

        assert depart_res.success is True
        accepted_ord.refresh_from_db()
        requested_ord.refresh_from_db()
        trip.refresh_from_db()

        assert accepted_ord.status == OrderStatus.BOUNCED
        assert requested_ord.status == OrderStatus.CANCELLED
        assert trip.remaining_weight_kg == Decimal("100.00")
        assert OrderReview.available_objects.filter(
            order=accepted_ord,
            reason=OrderReviewReason.BOUNCED,
            status=OrderReviewStatus.PENDING,
        ).exists()
        assert any(
            call.args[0] == "apps.transit.tasks.issue_order_refund_task"
            for call in mock_queue.call_args_list
        )

        # Separate trip cancel cascade
        trip2 = TransitTripFactory(
            total_weight_kg=Decimal("80.00"),
            remaining_weight_kg=Decimal("80.00"),
        )
        ord2 = TransitOrderFactory(
            trip=trip2,
            total_weight_kg=Decimal("25.00"),
            status=OrderStatus.REQUESTED,
        )
        OrderService.accept(ord2.pk, driver=trip2.driver)
        cancel_res = TripService.cancel(
            trip2.pk, driver=trip2.driver, reason="Vehicle breakdown"
        )
        assert cancel_res.success is True
        ord2.refresh_from_db()
        trip2.refresh_from_db()
        assert ord2.status == OrderStatus.CANCELLED
        assert ord2.cancelled_by == OrderEventRole.SYSTEM
        assert trip2.remaining_weight_kg == Decimal("80.00")
        assert ord2.events.filter(
            to_status=OrderStatus.CANCELLED, caused_by__isnull=False
        ).exists()


@pytest.mark.django_db
class TestPaymentWebhookHooksAndSweeps:
    """
    Verify PaymentService.on_webhook, ClassRegistry hooks, and Celery timeout sweeps.
    """

    def test_payment_webhook_captures_and_handles_late_webhook_refund(self):
        """Pay-at-request captures into requested; late webhook on expired queues refund."""
        trip = TransitTripFactory()
        order = TransitOrderFactory(
            trip=trip,
            status=OrderStatus.PAYMENT_PENDING,
            payment_timing=PaymentTiming.PAY_AT_REQUEST,
            payment_expires_at=timezone.now() + timedelta(minutes=10),
            request_expires_at=None,
        )

        cap_res = PaymentService.on_webhook(event_id="evt-1", order_id=order.pk)
        assert cap_res.success is True
        assert cap_res.status == OrderStatus.REQUESTED
        order.refresh_from_db()
        assert order.request_expires_at is not None

        # Duplicate webhook event_id replays idempotently
        dup_res = PaymentService.on_webhook(event_id="evt-1", order_id=order.pk)
        assert dup_res.replayed is True

        # Expired order receiving late webhook queues refund without changing status
        expired_order = TransitOrderFactory(
            trip=trip,
            status=OrderStatus.EXPIRED,
            payment_timing=PaymentTiming.PAY_AT_REQUEST,
            request_expires_at=None,
        )
        with patch("apps.transit.services.payment_service.queue_task") as mock_queue:
            late_res = PaymentService.on_webhook(
                event_id="evt-late-1", order_id=expired_order.pk
            )
        assert late_res.success is True
        assert late_res.data["late_webhook_refund_queued"] is True
        mock_queue.assert_called_once()

    def test_class_registry_hooks_execute(self):
        """Verify default ClassRegistry hooks execute cleanly without error."""
        assert hook_registry.get("on_cancel_penalty") is not None
        assert hook_registry.get("on_bounce_penalty") is not None
        assert hook_registry.get("on_delivered") is not None
        run_post_commit_hook("on_delivered", order_id="ord-1", trip_id="trip-1")

    def test_timeout_sweep_tasks_and_redis_singleton_lock(self):
        """Sweeps expire overdue orders and skip execution when Redis lock is held."""
        past = timezone.now() - timedelta(minutes=5)
        trip = TransitTripFactory(
            total_weight_kg=Decimal("100.00"),
            remaining_weight_kg=Decimal("70.00"),
        )
        pay_exp = TransitOrderFactory(
            trip=trip,
            status=OrderStatus.PAYMENT_PENDING,
            payment_timing=PaymentTiming.PAY_AT_REQUEST,
            payment_expires_at=past,
            request_expires_at=None,
        )
        req_exp = TransitOrderFactory(
            trip=trip,
            status=OrderStatus.REQUESTED,
            request_expires_at=past,
        )
        pay_due = TransitOrderFactory(
            trip=trip,
            status=OrderStatus.ACCEPTED,
            payment_timing=PaymentTiming.PAY_AFTER_ACCEPT,
            total_weight_kg=Decimal("30.00"),
            payment_due_at=past,
            request_expires_at=None,
        )

        # Simulate active lock blocking payment_timeouts sweep
        cache.set("test_schema:transit:sweep:payment_timeouts", "1", timeout=30)
        assert sweep_payment_timeouts_task() == 0
        cache.delete("test_schema:transit:sweep:payment_timeouts")

        assert sweep_payment_timeouts_task() == 1
        assert sweep_request_timeouts_task() == 1
        assert sweep_payment_overdue_task() == 1

        pay_exp.refresh_from_db()
        req_exp.refresh_from_db()
        pay_due.refresh_from_db()
        trip.refresh_from_db()

        assert pay_exp.status == OrderStatus.EXPIRED
        assert req_exp.status == OrderStatus.EXPIRED
        assert pay_due.status == OrderStatus.CANCELLED
        assert trip.remaining_weight_kg == Decimal("100.00")
