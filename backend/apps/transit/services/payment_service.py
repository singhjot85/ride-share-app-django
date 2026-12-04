"""
PaymentService: idempotent Razorpay webhook handler for TransitOrder payments.
"""

from __future__ import annotations

from typing import Any

from core.utils.tasks import queue_task
from django.db import transaction

from apps.transit import get_transit_order_model, get_transit_trip_model
from apps.transit.constants import OrderEventRole, OrderStatus
from apps.transit.fsm.executor import FSMContext, FSMExecutor
from apps.transit.fsm.types import ReasonCode, TransitionResult
from apps.transit.services.order_service import ORDER_EXECUTOR

LATE_WEBHOOK_STATES = frozenset(
    {
        OrderStatus.EXPIRED,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
        OrderStatus.BOUNCED,
    }
)


class PaymentService:
    """
    Handles payment gateway webhook events with idempotency and late-capture refunds.
    """

    @staticmethod
    def on_webhook(
        *,
        event_id: str,
        order_id: Any,
        event_type: str = "payment.captured",
    ) -> TransitionResult:
        """
        Process a payment webhook idempotently under ``trip -> order`` locking.

        - If order is ``payment_pending``, transitions to ``requested``.
        - If order already timed out / cancelled / rejected (late webhook),
          queues an immediate post-commit refund without mutating order status.
        - Duplicate ``event_id`` replays return the stored IdempotencyKey response.
        """
        command = "payment.webhook"
        idempotency_key = f"webhook:{event_id}"
        replay = ORDER_EXECUTOR.check_idempotency(idempotency_key, command)
        if replay is not None:
            return replay

        if event_type != "payment.captured":
            return TransitionResult(
                success=True,
                data={"ignored_event_type": event_type},
            )

        order_model = get_transit_order_model()
        trip_model = get_transit_trip_model()
        trip_id = (
            order_model.available_objects.filter(pk=order_id)
            .values_list("trip_id", flat=True)
            .first()
        )
        if trip_id is None:
            return TransitionResult(success=False, reason_code=ReasonCode.NOT_FOUND)

        with transaction.atomic():
            trip = trip_model.available_objects.select_for_update().get(pk=trip_id)
            order = order_model.available_objects.select_for_update().get(pk=order_id)

            if order.status == OrderStatus.PAYMENT_PENDING:
                ctx = FSMContext(
                    entity=order,
                    trip=trip,
                    event="payment_captured",
                    actor=None,
                    actor_type=OrderEventRole.SYSTEM,
                    reason=f"Payment captured ({event_id})",
                )
                return ORDER_EXECUTOR.execute(
                    ctx,
                    idempotency_key=idempotency_key,
                    command=command,
                )

            late_refund = order.status in LATE_WEBHOOK_STATES
            if late_refund:
                queue_task(
                    "apps.transit.tasks.issue_order_refund_task",
                    on_commit=True,
                    idempotency_key=f"late-refund-{event_id}",
                    task_kwargs={
                        "order_id": str(order.pk),
                        "reason": f"late_webhook:{order.status}",
                    },
                )

            result = TransitionResult(
                success=True,
                status=order.status,
                data={
                    "order_id": str(order.pk),
                    "late_webhook_refund_queued": late_refund,
                },
            )
            FSMExecutor._record_idempotency(idempotency_key, command, result)
            return result
