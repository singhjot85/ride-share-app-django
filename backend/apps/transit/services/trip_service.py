"""
TripService: transactional entrypoints and order-cascade orchestration for TransitTrip.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from decimal import Decimal

from django.db import transaction

from apps.transit import (
    get_transit_order_model,
    get_transit_trip_model,
    get_trip_status_event_model,
)
from apps.transit.constants import OrderEventRole, OrderStatus, TripStatus
from apps.transit.fsm.executor import FSMContext, FSMExecutor
from apps.transit.fsm.tables import TRIP_TRANSITIONS
from apps.transit.fsm.types import ReasonCode, TransitionResult
from apps.transit.services.order_service import OrderService

TRIP_EXECUTOR = FSMExecutor(
    transitions=TRIP_TRANSITIONS,
    event_model_getter=get_trip_status_event_model,
    entity_fk_name="trip",
    include_role_field=False,
)


class TripService:
    """
    Service owning transactions, lock ordering (trip -> orders by id), and cascades
    for all TransitTrip lifecycle commands.
    """

    @classmethod
    def create(
        cls,
        *,
        driver: Any,
        vehicle: Any,
        origin: Any,
        destination: Any,
        departure_at: Any,
        eta: Any,
        total_weight_kg: Decimal,
        price_per_kg: Decimal,
        path: Any,
        max_detour_km: int = 5,
        allows_hazardous: bool = False,
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """
        Create a new TransitTrip in ``open`` state and record its initial TripStatusEvent.
        """
        command = "trip.create"
        replay = TRIP_EXECUTOR.check_idempotency(idempotency_key, command)
        if replay is not None:
            return replay

        trip_model = get_transit_trip_model()
        event_model = get_trip_status_event_model()

        with transaction.atomic():
            trip = trip_model.available_objects.create(
                driver=driver,
                vehicle=vehicle,
                origin=origin,
                destination=destination,
                departure_at=departure_at,
                eta=eta,
                total_weight_kg=total_weight_kg,
                remaining_weight_kg=total_weight_kg,
                price_per_kg=price_per_kg,
                path=path,
                max_detour_km=max_detour_km,
                allows_hazardous=allows_hazardous,
                status=TripStatus.OPEN,
            )
            event_obj = event_model.available_objects.create(
                trip=trip,
                from_status="",
                to_status=TripStatus.OPEN,
                event="create",
                actor=driver,
                actor_type=OrderEventRole.DRIVER,
                reason="Trip opened by driver",
            )
            result = TransitionResult(
                success=True,
                status=TripStatus.OPEN,
                data={"trip_id": str(trip.pk)},
                event_id=str(event_obj.pk),
            )
            FSMExecutor._record_idempotency(idempotency_key, command, result)
            return result

    @staticmethod
    def _execute_trip_command(
        trip_id: Any,
        event: str,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
        cascade_map: dict[str, str] | None = None,
    ) -> TransitionResult:
        command = f"trip.{event}"
        replay = TRIP_EXECUTOR.check_idempotency(idempotency_key, command)
        if replay is not None:
            return replay

        trip_model = get_transit_trip_model()
        order_model = get_transit_order_model()

        with transaction.atomic():
            # Strict lock order: TransitTrip first, then TransitOrders sorted by id.
            trip = (
                trip_model.available_objects.select_for_update()
                .filter(pk=trip_id)
                .first()
            )
            if trip is None:
                return TransitionResult(success=False, reason_code=ReasonCode.NOT_FOUND)

            orders = list(
                order_model.available_objects.select_for_update()
                .filter(trip=trip)
                .order_by("id")
            )
            ctx = FSMContext(
                entity=trip,
                trip=trip,
                event=event,
                actor=driver,
                actor_type=OrderEventRole.DRIVER,
                reason=reason,
                orders=orders,
            )
            result = TRIP_EXECUTOR.execute(
                ctx,
                idempotency_key=idempotency_key,
                command=command,
            )
            if not result.success or not cascade_map:
                return result

            cascaded: list[dict[str, str]] = []
            for order in orders:
                cascade_event = cascade_map.get(order.status)
                if cascade_event:
                    ord_res = OrderService.cascade_from_trip(
                        order,
                        trip,
                        cascade_event,
                        caused_by=ctx.event_obj,
                        reason=reason or f"Cascade from trip.{event}",
                    )
                    if ord_res.success:
                        cascaded.append(
                            {
                                "order_id": str(order.pk),
                                "status": ord_res.status,
                            }
                        )
            result.data["cascaded_orders"] = cascaded
            return result

    @classmethod
    def depart(
        cls,
        trip_id: Any,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """
        Transition trip from ``open`` to ``in_transit``, bouncing unpicked
        accepted orders and cancelling unaccepted requests.
        """
        return cls._execute_trip_command(
            trip_id,
            "depart",
            driver=driver,
            reason=reason,
            idempotency_key=idempotency_key,
            cascade_map={
                OrderStatus.ACCEPTED: "trip_departed",
                OrderStatus.REQUESTED: "trip_cancelled",
                OrderStatus.PAYMENT_PENDING: "trip_cancelled",
            },
        )

    @classmethod
    def complete(
        cls,
        trip_id: Any,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """
        Transition trip from ``in_transit`` to ``completed`` when no orders
        remain in ``picked_up``.
        """
        return cls._execute_trip_command(
            trip_id,
            "complete",
            driver=driver,
            reason=reason,
            idempotency_key=idempotency_key,
        )

    @classmethod
    def cancel(
        cls,
        trip_id: Any,
        *,
        driver: Any,
        reason: str = "",
        idempotency_key: str | None = None,
    ) -> TransitionResult:
        """
        Cancel an ``open`` or ``in_transit`` trip (if no orders are in flight),
        cascading cancellation and capacity restoration to remaining orders.
        """
        return cls._execute_trip_command(
            trip_id,
            "cancel",
            driver=driver,
            reason=reason,
            idempotency_key=idempotency_key,
            cascade_map={
                OrderStatus.PAYMENT_PENDING: "trip_cancelled",
                OrderStatus.REQUESTED: "trip_cancelled",
                OrderStatus.ACCEPTED: "trip_cancelled",
            },
        )
