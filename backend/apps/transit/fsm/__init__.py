"""
Transit finite-state machine package.
"""

from apps.transit.fsm.context import fsm_execution_context, is_fsm_execution_active
from apps.transit.fsm.executor import FSMContext, FSMExecutor
from apps.transit.fsm.hooks import (
    BaseTransitHook,
    hook_registry,
    run_post_commit_hook,
)
from apps.transit.fsm.tables import ORDER_TRANSITIONS, TRIP_TRANSITIONS
from apps.transit.fsm.types import ReasonCode, Transition, TransitionResult

__all__ = [
    "BaseTransitHook",
    "FSMContext",
    "FSMExecutor",
    "ORDER_TRANSITIONS",
    "ReasonCode",
    "TRIP_TRANSITIONS",
    "Transition",
    "TransitionResult",
    "fsm_execution_context",
    "hook_registry",
    "is_fsm_execution_active",
    "run_post_commit_hook",
]
