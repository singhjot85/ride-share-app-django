"""
Celery tasks for Transit post-commit notifications, refunds, and timeout sweeps.
"""

from __future__ import annotations

import logging

from celery import shared_task

from apps.transit.fsm.hooks import run_post_commit_hook

LOGGER = logging.getLogger(__name__)


@shared_task(name="apps.transit.tasks.send_order_notification_task")
def send_order_notification_task(
    order_id: str,
    event: str,
    to_status: str,
) -> str:
    """
    Dispatch order lifecycle notification (POC structured log stub).

    Never logs PII or OTP secrets.
    """
    LOGGER.info(
        "Transit notification queued: order_id=%s event=%s to_status=%s",
        order_id,
        event,
        to_status,
    )
    return f"notified:{order_id}:{to_status}"


@shared_task(name="apps.transit.tasks.issue_order_refund_task")
def issue_order_refund_task(
    order_id: str,
    reason: str = "",
) -> str:
    """
    Trigger Razorpay refund for a prepaid order that was unwound (POC stub).
    """
    LOGGER.info(
        "Transit refund queued: order_id=%s reason=%s",
        order_id,
        reason,
    )
    return f"refund_queued:{order_id}"


@shared_task(name="apps.transit.tasks.run_transit_hook_task")
def run_transit_hook_task(
    hook_name: str,
    **payload: str,
) -> str:
    """
    Execute a registered ``hook_registry`` post-commit hook inside a Celery worker.

    Args:
        hook_name (str): Key in ``apps.transit.fsm.hooks.hook_registry``.
        **payload (str): Non-sensitive IDs and metadata forwarded to the hook.

    Returns:
        str: Structured execution marker for Celery result inspection.
    """
    run_post_commit_hook(hook_name, **payload)
    return f"hook:{hook_name}"
