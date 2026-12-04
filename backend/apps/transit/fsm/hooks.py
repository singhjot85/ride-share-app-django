"""
Post-commit lifecycle hook registry for Transit FSM side effects.

Uses ``core.utils.registry.ClassRegistry`` to map hook names
(``on_cancel_penalty``, ``on_bounce_penalty``, ``on_delivered``) to handler
classes with a ``handle(**payload)`` method.
"""

from __future__ import annotations

import logging
from typing import Any

from core.utils.registry import ClassRegistry

LOGGER = logging.getLogger(__name__)


class BaseTransitHook:
    """
    Base class for post-commit Transit lifecycle hook handlers.

    Subclasses override ``handle(**payload)`` to implement domain side effects
    such as penalty calculation or driver payout settlement.
    """

    def handle(self, **payload: Any) -> None:
        """
        Execute the hook with structured, PII-free lifecycle metadata.

        Args:
            **payload (Any): Keyword context including entity IDs and actor role.
        """
        LOGGER.info(
            "Transit hook %s executed (POC no-op): %s",
            self.__class__.__name__,
            payload,
        )


class CancelPenaltyHook(BaseTransitHook):
    """
    POC no-op hook triggered after an accepted order is cancelled.
    """


class BouncePenaltyHook(BaseTransitHook):
    """
    POC no-op hook triggered after an accepted order bounces at trip departure.
    """


class DeliveredPayoutHook(BaseTransitHook):
    """
    POC no-op hook triggered after an order reaches ``delivered``.
    """


hook_registry = ClassRegistry()
hook_registry.register(CancelPenaltyHook, key="on_cancel_penalty")
hook_registry.register(BouncePenaltyHook, key="on_bounce_penalty")
hook_registry.register(DeliveredPayoutHook, key="on_delivered")


def run_post_commit_hook(name: str, **payload: Any) -> None:
    """
    Resolve and invoke the registered hook handler for ``name``.

    Never logs PII or secrets; callers must pass IDs and non-sensitive metadata only.

    Args:
        name (str): Registered lifecycle hook key.
        **payload (Any): Non-sensitive keyword payload forwarded to ``handle()``.
    """
    handler_cls = hook_registry.get(name)
    if handler_cls is None:
        LOGGER.info("Transit hook %s has no registered handler: %s", name, payload)
        return

    handler_cls().handle(**payload)
