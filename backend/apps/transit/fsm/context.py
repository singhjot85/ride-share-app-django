"""
ContextVar guard ensuring TransitOrder and TransitTrip status changes only occur inside FSMExecutor.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

_FSM_ACTIVE: ContextVar[bool] = ContextVar("transit_fsm_active", default=False)


def is_fsm_execution_active() -> bool:
    """
    Return True when code is currently executing inside ``fsm_execution_context()``.
    """
    return _FSM_ACTIVE.get()


@contextmanager
def fsm_execution_context() -> Iterator[None]:
    """
    Mark the current execution context as authorized to persist FSM status updates.
    """
    token = _FSM_ACTIVE.set(True)
    try:
        yield
    finally:
        _FSM_ACTIVE.reset(token)
