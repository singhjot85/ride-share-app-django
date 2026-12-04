"""
Declarative Order and Trip finite-state machine transition tables, guards, and effects.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from core.utils.tasks import queue_task
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.transit import (
    app_settings,
    get_order_review_model,
    get_transit_order_model,
)
from apps.transit.constants import (
    OrderEventRole,
    OrderReviewReason,
    OrderReviewStatus,
    OrderStatus,
    PaymentTiming,
    TripStatus,
)
from apps.transit.fsm.types import Transition

if TYPE_CHECKING:
    from collections.abc import Callable

    from apps.transit.fsm.executor import FSMContext


class OrderGuards:
    """
    Stateless guard predicates evaluated before TransitOrder transitions.
    """

    @staticmethod
    def trip_open(ctx: FSMContext) -> tuple[bool, str]:
        """
        Verify the parent trip is still in ``open`` status.

        Args:
            ctx (FSMContext): Execution context with locked ``trip``.

        Returns:
            tuple[bool, str]: ``(True, "")`` if open, else ``(False, "trip_not_open")``.
        """
        return ctx.trip.status == TripStatus.OPEN, "trip_not_open"

    @staticmethod
    def trip_active_for_pickup(ctx: FSMContext) -> tuple[bool, str]:
        """
        Verify the parent trip is ``open`` or ``in_transit`` when picking up cargo.

        Args:
            ctx (FSMContext): Execution context with locked ``trip``.

        Returns:
            tuple[bool, str]: ``(True, "")`` if active, else ``(False, "trip_not_active")``.
        """
        return (
            ctx.trip.status in (TripStatus.OPEN, TripStatus.IN_TRANSIT),
            "trip_not_active",
        )

    @staticmethod
    def has_capacity(ctx: FSMContext) -> tuple[bool, str]:
        """
        Verify the trip's remaining weight capacity covers the order weight.

        Args:
            ctx (FSMContext): Execution context with locked ``trip`` and ``entity``.

        Returns:
            tuple[bool, str]: ``(True, "")`` if sufficient, else ``(False, "insufficient_capacity")``.
        """
        return (
            ctx.trip.remaining_weight_kg >= ctx.entity.total_weight_kg,
            "insufficient_capacity",
        )

    @staticmethod
    def no_pending_ops_review(ctx: FSMContext) -> tuple[bool, str]:
        """
        Block order acceptance while an ``OrderReview`` record remains ``pending``.

        Args:
            ctx (FSMContext): Execution context holding the target order.

        Returns:
            tuple[bool, str]: ``(True, "")`` if clear, else ``(False, "pending_ops_review")``.
        """
        has_pending = (
            get_order_review_model()
            .available_objects.filter(
                order=ctx.entity,
                status=OrderReviewStatus.PENDING,
            )
            .exists()
        )
        return not has_pending, "pending_ops_review"

    @staticmethod
    def payment_settled(ctx: FSMContext) -> tuple[bool, str]:
        """
        Ensure ``pay_after_accept`` orders are marked settled before pickup.

        Args:
            ctx (FSMContext): Execution context with optional ``payment_settled`` flag.

        Returns:
            tuple[bool, str]: ``(True, "")`` if settled or prepaid, else ``(False, "payment_not_settled")``.
        """
        if (
            ctx.entity.payment_timing == PaymentTiming.PAY_AFTER_ACCEPT
            and ctx.payload.get("payment_settled") is False
        ):
            return False, "payment_not_settled"
        return True, ""

    @staticmethod
    def _validate_otp(
        ctx: FSMContext,
        field_name: str,
        validator_name: str,
        invalid_code: str,
        locked_code: str,
    ) -> tuple[bool, str]:
        stored_hash = getattr(ctx.entity, field_name, "")
        if not stored_hash:
            return True, ""

        otp_code = ctx.payload.get("otp_code", "")
        order_model = get_transit_order_model()
        validator = getattr(order_model.objects, validator_name)

        try:
            is_valid = validator(ctx.entity, otp_code)
        except ValidationError:
            return False, locked_code

        return (True, "") if is_valid else (False, invalid_code)

    @staticmethod
    def pickup_otp_valid(ctx: FSMContext) -> tuple[bool, str]:
        """
        Verify ``pickup_otp`` against Redis-throttled manager validation.

        Args:
            ctx (FSMContext): Execution context carrying ``payload["otp_code"]``.

        Returns:
            tuple[bool, str]: Validation result and failure code if invalid/locked.
        """
        return OrderGuards._validate_otp(
            ctx,
            "pickup_otp",
            "validate_pickup_otp",
            "invalid_pickup_otp",
            "pickup_otp_locked",
        )

    @staticmethod
    def delivery_otp_valid(ctx: FSMContext) -> tuple[bool, str]:
        """
        Verify ``delivery_otp`` against Redis-throttled manager validation.

        Args:
            ctx (FSMContext): Execution context carrying ``payload["otp_code"]``.

        Returns:
            tuple[bool, str]: Validation result and failure code if invalid/locked.
        """
        return OrderGuards._validate_otp(
            ctx,
            "delivery_otp",
            "validate_delivery_otp",
            "invalid_delivery_otp",
            "delivery_otp_locked",
        )


class TripGuards:
    """
    Stateless guard predicates evaluated before TransitTrip transitions.
    """

    @staticmethod
    def no_in_flight_orders(ctx: FSMContext) -> tuple[bool, str]:
        """
        Block trip completion or cancellation while any order is ``picked_up``.

        Args:
            ctx (FSMContext): Execution context holding locked ``orders``.

        Returns:
            tuple[bool, str]: ``(True, "")`` if none in flight, else ``(False, "orders_in_flight")``.
        """
        has_picked_up = any(o.status == OrderStatus.PICKED_UP for o in ctx.orders)
        return not has_picked_up, "orders_in_flight"


class OrderEffects:
    """
    Transactional side effects executed inside ``FSMExecutor`` for TransitOrders.
    """

    @staticmethod
    def payment_captured(ctx: FSMContext) -> None:
        """
        Move a ``pay_at_request`` order into the driver-acceptance window.

        Side effects:
            Clears ``payment_expires_at`` and sets ``request_expires_at``.
        """
        now = timezone.now()
        ctx.entity.payment_expires_at = None
        ctx.entity.request_expires_at = now + timedelta(
            seconds=app_settings.REQUEST_EXPIRY_SECONDS
        )
        ctx.extra_update_fields.update({"payment_expires_at", "request_expires_at"})

    @staticmethod
    def accept_order(ctx: FSMContext) -> None:
        """
        Reserve trip capacity, clear request expiry, and issue pickup OTP hash.

        Side effects:
            - Decrements and saves ``trip.remaining_weight_kg``.
            - Sets ``payment_due_at`` when ``payment_timing == pay_after_accept``.
            - Populates ``order.pickup_otp`` hash and ``ctx.result_data["pickup_otp"]``.
        """
        ctx.trip.remaining_weight_kg -= ctx.entity.total_weight_kg
        ctx.trip.save(update_fields=["remaining_weight_kg"])

        ctx.entity.request_expires_at = None
        ctx.extra_update_fields.update({"request_expires_at", "pickup_otp"})

        if ctx.entity.payment_timing == PaymentTiming.PAY_AFTER_ACCEPT:
            ctx.entity.payment_due_at = timezone.now() + timedelta(
                seconds=app_settings.PAYMENT_DUE_SECONDS
            )
            ctx.extra_update_fields.add("payment_due_at")

        order_model = get_transit_order_model()
        raw_pickup_otp = order_model.objects.create_pickup_otp(ctx.entity, commit=False)
        ctx.result_data["pickup_otp"] = raw_pickup_otp

    @staticmethod
    def restore_capacity(ctx: FSMContext) -> None:
        """
        Return the order's reserved weight back to ``trip.remaining_weight_kg``.

        Side effects:
            Increments and saves ``trip.remaining_weight_kg``.
        """
        ctx.trip.remaining_weight_kg += ctx.entity.total_weight_kg
        ctx.trip.save(update_fields=["remaining_weight_kg"])

    @staticmethod
    def set_cancelled_by(ctx: FSMContext) -> None:
        """
        Record ``ctx.actor_type`` on ``order.cancelled_by``.
        """
        ctx.entity.cancelled_by = ctx.actor_type
        ctx.extra_update_fields.add("cancelled_by")

    @staticmethod
    def pickup_order(ctx: FSMContext) -> None:
        """
        Timestamp pickup and generate the recipient delivery OTP hash.

        Side effects:
            Sets ``picked_up_at``, populates ``delivery_otp`` hash, and returns raw
            OTP in ``ctx.result_data["delivery_otp"]`` for notification dispatch.
        """
        ctx.entity.picked_up_at = timezone.now()
        order_model = get_transit_order_model()
        raw_delivery_otp = order_model.objects.create_delivery_otp(
            ctx.entity, commit=False
        )
        ctx.extra_update_fields.update({"picked_up_at", "delivery_otp"})
        ctx.result_data["delivery_otp"] = raw_delivery_otp

    @staticmethod
    def deliver_order(ctx: FSMContext) -> None:
        """
        Record delivery completion timestamp on ``order.delivered_at``.
        """
        ctx.entity.delivered_at = timezone.now()
        ctx.extra_update_fields.add("delivered_at")

    @staticmethod
    def create_bounce_review(ctx: FSMContext) -> None:
        """
        Queue a pending ``OrderReview(reason="bounced")`` entry for ops triage.
        """
        get_order_review_model().available_objects.get_or_create(
            order=ctx.entity,
            reason=OrderReviewReason.BOUNCED,
            status=OrderReviewStatus.PENDING,
        )

    @staticmethod
    def queue_refund_if_prepaid(ctx: FSMContext) -> None:
        """
        Register a post-commit Celery refund task for unwound ``pay_at_request`` orders.
        """
        if ctx.entity.payment_timing != PaymentTiming.PAY_AT_REQUEST:
            return

        def _enqueue(inner_ctx: FSMContext) -> None:
            queue_task(
                "apps.transit.tasks.issue_order_refund_task",
                on_commit=True,
                idempotency_key=f"refund-{inner_ctx.entity.pk}-{inner_ctx.event}",
                task_kwargs={
                    "order_id": str(inner_ctx.entity.pk),
                    "reason": inner_ctx.event,
                },
            )

        ctx.post_commit_callbacks.append(_enqueue)


# ---------------------------------------------------------------------------
# Post-commit Celery task dispatchers (on_commit=True)
# ---------------------------------------------------------------------------


def _notify_order_transition(ctx: FSMContext) -> None:
    """
    Queue order lifecycle notification task after transaction commit.
    """
    queue_task(
        "apps.transit.tasks.send_order_notification_task",
        on_commit=True,
        idempotency_key=f"notify-order-{ctx.entity.pk}-{ctx.event_obj.pk}",
        task_kwargs={
            "order_id": str(ctx.entity.pk),
            "event": ctx.event,
            "to_status": ctx.entity.status,
        },
    )


def _post_commit_hook(hook_name: str) -> Callable[[FSMContext], None]:
    """
    Build a callback that queues ``run_transit_hook_task`` after transaction commit.
    """

    def _runner(ctx: FSMContext) -> None:
        queue_task(
            "apps.transit.tasks.run_transit_hook_task",
            on_commit=True,
            idempotency_key=f"hook-{hook_name}-{ctx.entity.pk}-{ctx.event_obj.pk}",
            task_kwargs={
                "hook_name": hook_name,
                "order_id": str(ctx.entity.pk),
                "trip_id": str(ctx.trip.pk),
                "actor_type": ctx.actor_type,
            },
        )

    return _runner


# ---------------------------------------------------------------------------
# Transition Tables
# ---------------------------------------------------------------------------
# TODO(rules-engine): Move ORDER_TRANSITIONS and TRIP_TRANSITIONS into the
# core rules engine once core builds out a declarative rules engine.

_ORDER_TRANSITION_LIST: tuple[Transition, ...] = (
    # From PAYMENT_PENDING
    Transition(
        from_state=OrderStatus.PAYMENT_PENDING,
        event="payment_captured",
        to_state=OrderStatus.REQUESTED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(OrderEffects.payment_captured,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.PAYMENT_PENDING,
        event="payment_timeout",
        to_state=OrderStatus.EXPIRED,
        actors=(OrderEventRole.SYSTEM,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.PAYMENT_PENDING,
        event="cancel",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SHIPPER,),
        effects=(OrderEffects.set_cancelled_by,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.PAYMENT_PENDING,
        event="trip_cancelled",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(OrderEffects.set_cancelled_by,),
        post_commit=(_notify_order_transition,),
    ),
    # From REQUESTED
    Transition(
        from_state=OrderStatus.REQUESTED,
        event="accept",
        to_state=OrderStatus.ACCEPTED,
        actors=(OrderEventRole.DRIVER,),
        guards=(
            OrderGuards.trip_open,
            OrderGuards.has_capacity,
            OrderGuards.no_pending_ops_review,
        ),
        effects=(OrderEffects.accept_order,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.REQUESTED,
        event="reject",
        to_state=OrderStatus.REJECTED,
        actors=(OrderEventRole.DRIVER,),
        effects=(OrderEffects.queue_refund_if_prepaid,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.REQUESTED,
        event="request_timeout",
        to_state=OrderStatus.EXPIRED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(OrderEffects.queue_refund_if_prepaid,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.REQUESTED,
        event="cancel",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SHIPPER,),
        effects=(
            OrderEffects.set_cancelled_by,
            OrderEffects.queue_refund_if_prepaid,
        ),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.REQUESTED,
        event="trip_cancelled",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(
            OrderEffects.set_cancelled_by,
            OrderEffects.queue_refund_if_prepaid,
        ),
        post_commit=(_notify_order_transition,),
    ),
    # From ACCEPTED
    Transition(
        from_state=OrderStatus.ACCEPTED,
        event="pickup",
        to_state=OrderStatus.PICKED_UP,
        actors=(OrderEventRole.DRIVER,),
        guards=(
            OrderGuards.trip_active_for_pickup,
            OrderGuards.payment_settled,
            OrderGuards.pickup_otp_valid,
        ),
        effects=(OrderEffects.pickup_order,),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.ACCEPTED,
        event="payment_overdue",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(OrderEffects.set_cancelled_by, OrderEffects.restore_capacity),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.ACCEPTED,
        event="cancel",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SHIPPER, OrderEventRole.DRIVER),
        effects=(
            OrderEffects.set_cancelled_by,
            OrderEffects.restore_capacity,
            OrderEffects.queue_refund_if_prepaid,
        ),
        post_commit=(
            _notify_order_transition,
            _post_commit_hook("on_cancel_penalty"),
        ),
    ),
    Transition(
        from_state=OrderStatus.ACCEPTED,
        event="trip_cancelled",
        to_state=OrderStatus.CANCELLED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(
            OrderEffects.set_cancelled_by,
            OrderEffects.restore_capacity,
            OrderEffects.queue_refund_if_prepaid,
        ),
        post_commit=(_notify_order_transition,),
    ),
    Transition(
        from_state=OrderStatus.ACCEPTED,
        event="trip_departed",
        to_state=OrderStatus.BOUNCED,
        actors=(OrderEventRole.SYSTEM,),
        effects=(
            OrderEffects.restore_capacity,
            OrderEffects.create_bounce_review,
            OrderEffects.queue_refund_if_prepaid,
        ),
        post_commit=(
            _notify_order_transition,
            _post_commit_hook("on_bounce_penalty"),
        ),
    ),
    # From PICKED_UP
    Transition(
        from_state=OrderStatus.PICKED_UP,
        event="deliver",
        to_state=OrderStatus.DELIVERED,
        actors=(OrderEventRole.DRIVER,),
        guards=(OrderGuards.delivery_otp_valid,),
        effects=(OrderEffects.deliver_order,),
        post_commit=(
            _notify_order_transition,
            _post_commit_hook("on_delivered"),
        ),
    ),
)

ORDER_TRANSITIONS: dict[tuple[str, str], Transition] = {
    (t.from_state, t.event): t for t in _ORDER_TRANSITION_LIST
}


_TRIP_TRANSITION_LIST: tuple[Transition, ...] = (
    Transition(
        from_state=TripStatus.OPEN,
        event="depart",
        to_state=TripStatus.IN_TRANSIT,
        actors=(OrderEventRole.DRIVER,),
    ),
    Transition(
        from_state=TripStatus.IN_TRANSIT,
        event="complete",
        to_state=TripStatus.COMPLETED,
        actors=(OrderEventRole.DRIVER,),
        guards=(TripGuards.no_in_flight_orders,),
    ),
    Transition(
        from_state=TripStatus.OPEN,
        event="cancel",
        to_state=TripStatus.CANCELLED,
        actors=(OrderEventRole.DRIVER,),
    ),
    Transition(
        from_state=TripStatus.IN_TRANSIT,
        event="cancel",
        to_state=TripStatus.CANCELLED,
        actors=(OrderEventRole.DRIVER,),
        guards=(TripGuards.no_in_flight_orders,),
    ),
)

TRIP_TRANSITIONS: dict[tuple[str, str], Transition] = {
    (t.from_state, t.event): t for t in _TRIP_TRANSITION_LIST
}
