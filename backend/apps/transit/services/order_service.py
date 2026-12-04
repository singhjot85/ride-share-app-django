"""
OrderService: transactional entrypoints for TransitOrder lifecycle commands.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.transit import (
    app_settings,
    get_order_status_event_model,
    get_transit_order_model,
    get_transit_trip_model,
)
from apps.transit.constants import (
    OrderEventRole,
    OrderStatus,
    PaymentTiming,
    TripStatus,
)
from apps.transit.fsm.executor import FSMContext, FSMExecutor
from apps.transit.fsm.tables import ORDER_TRANSITIONS
from apps.transit.fsm.types import ReasonCode, TransitionResult

ORDER_EXECUTOR = FSMExecutor(
    transitions=ORDER_TRANSITIONS,
    event_model_getter=get_order_status_event_model,
    entity_fk_name="order",
    include_role_field=True,
)


class OrderService:
    """
    Service owning transactions, lock ordering (trip -> order), and FSM execution
    for all TransitOrder commands.
    """

    @staticmethod
    def _execute_command(
        order_id: Any,
        event: str,
        *,
        actor: Any = None,
        actor_type: str = OrderEventRole.SYSTEM,
        reason: str = "",
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        command = f"order.{event}"
        replay = ORDER_EXECUTOR.check_idempotency(idempotency_key, command)
        if replay is not None:
            return replay

        order_model = get_transit_order_model()
        trip_model = get_transit_trip_model()

        trip_id = (
            order_model.available_objects.filter(pk=order_id)
            .values_list("trip_id", flat=True)
            .first()
        )
        if trip_id is None:
            return TransitionResult(
                success=False,
                reason_code=ReasonCode.NOT_FOUND,
            )

        with transaction.atomic():
            # Strict lock order: TransitTrip first, then TransitOrder.
            trip = trip_model.available_objects.select_for_update().get(pk=trip_id)
            order = order_model.available_objects.select_for_update().get(pk=order_id)
            ctx = FSMContext(
                entity=order,
                trip=trip,
                event=event,
                actor=actor,
                actor_type=actor_type,
                reason=reason,
                payload=payload or {},
            )
            return ORDER_EXECUTOR.execute(
                ctx,
                idempotency_key=idempotency_key,
                command=command,
            )

    @classmethod
    def create(
        cls,
        *,
        trip_id: Any,
        shipper: Any,
        pickup: Any,
        drop: Any,
        total_weight_kg: Decimal,
        price: Decimal,
        recipient_name: str,
        recipient_phone: str,
        recipient: Any = None,
        payment_timing: str | None = None,
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """
        Create a new TransitOrder in ``payment_pending`` or ``requested`` state.
        """
        command = "order.create"
        replay = ORDER_EXECUTOR.check_idempotency(idempotency_key, command)
        if replay is not None:
            return replay

        trip_model = get_transit_trip_model()
        order_model = get_transit_order_model()
        event_model = get_order_status_event_model()
        timing = payment_timing or app_settings.DEFAULT_PAYMENT_TIMING

        with transaction.atomic():
            trip = (
                trip_model.available_objects.select_for_update()
                .filter(pk=trip_id)
                .first()
            )
            if trip is None:
                return TransitionResult(success=False, reason_code=ReasonCode.NOT_FOUND)
            if trip.status != TripStatus.OPEN:
                return TransitionResult(
                    success=False,
                    status=trip.status,
                    reason_code=ReasonCode.guard_failed("trip_not_open"),
                )
            if trip.remaining_weight_kg < total_weight_kg:
                return TransitionResult(
                    success=False,
                    reason_code=ReasonCode.guard_failed("insufficient_capacity"),
                )

            now = timezone.now()
            if timing == PaymentTiming.PAY_AT_REQUEST:
                initial_status = OrderStatus.PAYMENT_PENDING
                payment_expires_at = now + timedelta(
                    seconds=app_settings.PAYMENT_EXPIRY_SECONDS
                )
                request_expires_at = None
            else:
                initial_status = OrderStatus.REQUESTED
                payment_expires_at = None
                request_expires_at = now + timedelta(
                    seconds=app_settings.REQUEST_EXPIRY_SECONDS
                )

            order = order_model.available_objects.create(
                trip=trip,
                shipper=shipper,
                recipient=recipient,
                recipient_name=recipient_name,
                recipient_phone=recipient_phone,
                pickup=pickup,
                drop=drop,
                total_weight_kg=total_weight_kg,
                price=price,
                status=initial_status,
                payment_timing=timing,
                payment_expires_at=payment_expires_at,
                request_expires_at=request_expires_at,
                idempotency_key=idempotency_key,
            )
            event_obj = event_model.available_objects.create(
                order=order,
                from_status="",
                to_status=initial_status,
                event="create",
                actor=shipper,
                actor_type=OrderEventRole.SHIPPER,
                role=OrderEventRole.SHIPPER,
                reason="Order created by shipper",
            )
            result = TransitionResult(
                success=True,
                status=initial_status,
                data={"order_id": str(order.pk)},
                event_id=str(event_obj.pk),
            )
            FSMExecutor._record_idempotency(idempotency_key, command, result)
            return result

    @classmethod
    def accept(
        cls,
        order_id: Any,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """Driver accepts a requested order, reserving capacity on the trip."""
        return cls._execute_command(
            order_id,
            "accept",
            actor=driver,
            actor_type=OrderEventRole.DRIVER,
            reason=reason,
            idempotency_key=idempotency_key,
        )

    @classmethod
    def reject(
        cls,
        order_id: Any,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """Driver rejects a requested order."""
        return cls._execute_command(
            order_id,
            "reject",
            actor=driver,
            actor_type=OrderEventRole.DRIVER,
            reason=reason,
            idempotency_key=idempotency_key,
        )

    @classmethod
    def cancel(
        cls,
        order_id: Any,
        *,
        actor: Any,
        actor_type: str,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """Shipper or driver cancels an order."""
        return cls._execute_command(
            order_id,
            "cancel",
            actor=actor,
            actor_type=actor_type,
            reason=reason,
            idempotency_key=idempotency_key,
        )

    @classmethod
    def pickup(
        cls,
        order_id: Any,
        *,
        driver: Any,
        otp_code: str = "",
        payment_settled: bool = True,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """Driver confirms cargo pickup with pickup OTP."""
        return cls._execute_command(
            order_id,
            "pickup",
            actor=driver,
            actor_type=OrderEventRole.DRIVER,
            reason=reason,
            payload={"otp_code": otp_code, "payment_settled": payment_settled},
            idempotency_key=idempotency_key,
        )

    @classmethod
    def deliver(
        cls,
        order_id: Any,
        *,
        driver: Any,
        otp_code: str = "",
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """Driver completes cargo delivery with recipient delivery OTP."""
        return cls._execute_command(
            order_id,
            "deliver",
            actor=driver,
            actor_type=OrderEventRole.DRIVER,
            reason=reason,
            payload={"otp_code": otp_code},
            idempotency_key=idempotency_key,
        )

    @classmethod
    def expire_payment(
        cls, order_id: Any, *, reason: str = "Payment timeout"
    ) -> TransitionResult:
        """System expires a pay-at-request order whose payment window elapsed."""
        return cls._execute_command(
            order_id,
            "payment_timeout",
            actor=None,
            actor_type=OrderEventRole.SYSTEM,
            reason=reason,
        )

    @classmethod
    def expire_request(
        cls, order_id: Any, *, reason: str = "Request timeout"
    ) -> TransitionResult:
        """System expires a requested order not accepted before ``request_expires_at``."""
        return cls._execute_command(
            order_id,
            "request_timeout",
            actor=None,
            actor_type=OrderEventRole.SYSTEM,
            reason=reason,
        )

    @classmethod
    def expire_payment_overdue(
        cls, order_id: Any, *, reason: str = "Payment overdue"
    ) -> TransitionResult:
        """System cancels an accepted pay-after-accept order after ``payment_due_at``."""
        return cls._execute_command(
            order_id,
            "payment_overdue",
            actor=None,
            actor_type=OrderEventRole.SYSTEM,
            reason=reason,
        )

    @staticmethod
    def cascade_from_trip(
        order: Any,
        trip: Any,
        event: str,
        *,
        caused_by: Any,
        reason: str = "",
    ) -> TransitionResult:
        """
        Execute a system cascade transition on an already-locked order inside
        a TripService transaction.
        """
        ctx = FSMContext(
            entity=order,
            trip=trip,
            event=event,
            actor=None,
            actor_type=OrderEventRole.SYSTEM,
            reason=reason,
            caused_by=caused_by,
        )
        return ORDER_EXECUTOR.execute(ctx, command=f"order.{event}")
