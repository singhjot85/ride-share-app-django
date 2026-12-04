"""
Transit finite-state machine package.
"""

from apps.transit.fsm.context import fsm_execution_context, is_fsm_execution_active

__all__ = [
    "fsm_execution_context",
    "is_fsm_execution_active",
]
