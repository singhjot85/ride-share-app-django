"""
Shared dataclasses and reason codes for the Transit finite-state machine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


class ReasonCode:
    """
    Standardized machine-readable reason codes returned by FSMExecutor.
    """

    INVALID_SOURCE_STATE = "invalid_source_state"
    WRONG_ACTOR = "wrong_actor"
    IDEMPOTENT_REPLAY = "idempotent_replay"
    NOT_FOUND = "not_found"

    @staticmethod
    def guard_failed(guard_name: str) -> str:
        """
        Format a guard failure reason code as ``guard_failed:<guard_name>``.
        """
        return f"guard_failed:{guard_name}"


@dataclass(frozen=True)
class Transition:
    """
    Declarative state transition specification for Order or Trip FSMs.

    Attributes:
        from_state: Required current status of the target entity.
        event: Command/event name triggering the transition.
        to_state: Target status persisted if actor and guards succeed.
        actors: Allowed ``OrderEventRole`` values for this transition.
        guards: Sequence of guard callables ``(ctx) -> (bool, str)``.
        effects: Sequence of effect callables ``(ctx) -> None`` executed inside
            ``transaction.atomic()`` before saving.
        post_commit: Sequence of callback callables ``(ctx) -> None`` scheduled
            via ``transaction.on_commit()``.
    """

    from_state: str
    event: str
    to_state: str
    actors: tuple[str, ...]
    guards: tuple[Callable[..., tuple[bool, str]], ...] = ()
    effects: tuple[Callable[..., None], ...] = ()
    post_commit: tuple[Callable[..., None], ...] = ()


@dataclass
class TransitionResult:
    """
    Uniform outcome returned by FSMExecutor and Transit service methods.
    """

    success: bool
    status: str = ""
    reason_code: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    replayed: bool = False
    event_id: str | None = None

    @property
    def http_status(self) -> int:
        """
        Map the transition outcome to an appropriate HTTP status code.
        """
        if self.success:
            return 200
        if self.reason_code == ReasonCode.NOT_FOUND:
            return 404
        if self.reason_code == ReasonCode.WRONG_ACTOR:
            return 403
        return 409
