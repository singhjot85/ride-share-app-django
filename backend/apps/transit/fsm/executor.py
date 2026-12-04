"""
Shared 10-step finite-state machine executor for TransitOrder and TransitTrip.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

from apps.transit import get_idempotency_key_model
from apps.transit.constants import OrderEventRole
from apps.transit.fsm.context import fsm_execution_context
from apps.transit.fsm.types import ReasonCode, Transition, TransitionResult


@dataclass
class FSMContext:
    """
    Mutable execution context passed to guards, effects, and post-commit callbacks.
    """

    entity: Any
    trip: Any
    event: str
    actor: Any = None
    actor_type: str = OrderEventRole.SYSTEM
    reason: str = ""
    payload: dict[str, Any] = field(default_factory=dict)
    caused_by: Any = None
    orders: list[Any] = field(default_factory=list)
    extra_update_fields: set[str] = field(default_factory=set)
    post_commit_callbacks: list[Callable[[FSMContext], None]] = field(
        default_factory=list
    )
    result_data: dict[str, Any] = field(default_factory=dict)
    event_obj: Any = None


def default_actor_authorizer(ctx: FSMContext) -> bool:
    """
    Verify actor ownership for shipper, driver, and system commands.
    """
    if ctx.actor_type == OrderEventRole.SYSTEM:
        return True
    if ctx.actor is None:
        return False
    if ctx.actor_type == OrderEventRole.DRIVER:
        return ctx.actor.pk == ctx.trip.driver_id
    if ctx.actor_type == OrderEventRole.SHIPPER:
        return (
            hasattr(ctx.entity, "shipper_id") and ctx.actor.pk == ctx.entity.shipper_id
        )
    return False


class FSMExecutor:
    """
    Declarative transition table executor for TransitOrder and TransitTrip.

    Enforces idempotent replay, source-state lookup, actor authorization, guards,
    ``fsm_execution_context()``-protected status writes, append-only audit events,
    and ``transaction.on_commit()`` side effects.
    """

    def __init__(
        self,
        transitions: dict[tuple[str, str], Transition],
        event_model_getter: Callable[[], Any],
        entity_fk_name: str,
        *,
        include_role_field: bool = False,
        actor_authorizer: Callable[[FSMContext], bool] = default_actor_authorizer,
    ) -> None:
        self.transitions = transitions
        self.event_model_getter = event_model_getter
        self.entity_fk_name = entity_fk_name
        self.include_role_field = include_role_field
        self.actor_authorizer = actor_authorizer

    @staticmethod
    def check_idempotency(
        idempotency_key: str | None,
        command: str,
    ) -> TransitionResult | None:
        """
        Look up an existing ``(idempotency_key, command)`` record for replay.

        Args:
            idempotency_key (str, optional): Caller-supplied idempotency token.
            command (str): Fully qualified command name (e.g. ``"order.accept"``).

        Returns:
            TransitionResult | None: Replayed result when found, otherwise None.
        """
        if not idempotency_key:
            return None

        idemp_model = get_idempotency_key_model()
        existing = idemp_model.available_objects.filter(
            key=idempotency_key,
            command=command,
        ).first()
        if not existing:
            return None

        body = existing.response_body or {}
        return TransitionResult(
            success=200 <= existing.response_status < 300,
            status=body.get("status", ""),
            reason_code=ReasonCode.IDEMPOTENT_REPLAY,
            data=body,
            replayed=True,
            event_id=body.get("event_id"),
        )

    def _record_audit_event(
        self,
        ctx: FSMContext,
        from_status: str,
        to_status: str,
    ) -> Any:
        """
        Persist an append-only status audit row for the executed transition.
        """
        event_model = self.event_model_getter()
        kwargs: dict[str, Any] = {
            self.entity_fk_name: ctx.entity,
            "from_status": from_status,
            "to_status": to_status,
            "event": ctx.event,
            "actor": ctx.actor,
            "actor_type": ctx.actor_type,
            "reason": ctx.reason,
        }

        if self.include_role_field:
            kwargs["role"] = ctx.actor_type
            kwargs["caused_by"] = ctx.caused_by

        return event_model.available_objects.create(**kwargs)

    @staticmethod
    def _record_idempotency(
        idempotency_key: str | None,
        command: str,
        result: TransitionResult,
    ) -> None:
        """
        Store the serialized command outcome when an ``idempotency_key`` was given.
        """
        if not idempotency_key:
            return

        idemp_model = get_idempotency_key_model()
        idemp_model.available_objects.get_or_create(
            key=idempotency_key,
            command=command,
            defaults={
                "response_status": result.http_status,
                "response_body": {
                    "status": result.status,
                    "reason_code": result.reason_code,
                    "event_id": result.event_id,
                    **result.data,
                },
            },
        )

    def execute(
        self,
        ctx: FSMContext,
        *,
        idempotency_key: str | None = None,
        command: str = "",
    ) -> TransitionResult:
        """
        Run steps 3-10 of the FSM pipeline inside an active DB transaction.

        Args:
            ctx (FSMContext): Execution context holding locked entity, trip, and actor.
            idempotency_key (str, optional): Token enabling idempotent replay.
            command (str, optional): Command identifier for IdempotencyKey storage.

        Returns:
            TransitionResult: Success/failure status, reason code, and payload.
        """
        cmd = command or f"{self.entity_fk_name}.{ctx.event}"
        replay = self.check_idempotency(idempotency_key, cmd)
        if replay is not None:
            return replay

        transition = self.transitions.get((ctx.entity.status, ctx.event))
        if transition is None:
            return TransitionResult(
                success=False,
                status=ctx.entity.status,
                reason_code=ReasonCode.INVALID_SOURCE_STATE,
            )

        if ctx.actor_type not in transition.actors or not self.actor_authorizer(ctx):
            return TransitionResult(
                success=False,
                status=ctx.entity.status,
                reason_code=ReasonCode.WRONG_ACTOR,
            )

        for guard in transition.guards:
            ok, guard_name = guard(ctx)
            if not ok:
                return TransitionResult(
                    success=False,
                    status=ctx.entity.status,
                    reason_code=ReasonCode.guard_failed(guard_name),
                )

        from_status = ctx.entity.status
        with fsm_execution_context():
            ctx.entity.status = transition.to_state
            for effect in transition.effects:
                effect(ctx)
            update_fields = ["status", *sorted(ctx.extra_update_fields)]
            ctx.entity.save(update_fields=update_fields)

        event_obj = self._record_audit_event(ctx, from_status, transition.to_state)
        ctx.event_obj = event_obj

        result = TransitionResult(
            success=True,
            status=transition.to_state,
            data=ctx.result_data,
            replayed=False,
            event_id=str(event_obj.pk),
        )
        self._record_idempotency(idempotency_key, cmd, result)

        for callback in (*transition.post_commit, *ctx.post_commit_callbacks):
            callback(ctx)

        return result
