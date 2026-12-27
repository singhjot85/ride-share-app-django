"""
Celery tasks for Transit post-commit notifications, refunds, hooks, and timeout sweeps.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from celery import shared_task
from core.apps.integrations import get_integration_model
from core.apps.security.exceptions import SecurityError
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from apps.transit import (
    app_settings,
    get_transit_order_model,
    get_transit_route_model,
)
from apps.transit.constants import (
    OrderStatus,
    PaymentTiming,
)
from apps.transit.fsm.hooks import run_post_commit_hook
from apps.transit.services.order_service import OrderService
from apps.transit.services.routing_service import RoutingError, RoutingService
from apps.transit.utils import (
    route_job_cache_key,
    serialize_route_suggestion,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from django.db.models import QuerySet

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


def _run_timeout_sweep(
    lock_name: str,
    queryset: QuerySet[Any],
    handler: Callable[[Any], Any],
    *,
    batch_size: int = 100,
    lock_ttl: int = 60,
) -> int:
    """
    Execute a timeout sweep guarded by a Redis singleton lock and ``skip_locked``.

    Args:
        lock_name (str): Unique sweep identifier for the Redis lock key.
        queryset (QuerySet): Unexecuted queryset of expired order candidates.
        handler (Callable): ``OrderService`` method invoked per locked order ID.
        batch_size (int, optional): Maximum orders processed per run. Defaults to 100.
        lock_ttl (int, optional): Redis lock TTL in seconds. Defaults to 60.

    Returns:
        int: Count of orders transitioned by this sweep invocation.
    """
    schema_name = getattr(connection, "schema_name", "public") or "public"
    lock_key = f"{schema_name}:transit:sweep:{lock_name}"
    if not cache.add(lock_key, "1", timeout=lock_ttl):
        return 0

    processed = 0
    try:
        with transaction.atomic():
            order_ids = list(
                queryset.select_for_update(skip_locked=True).values_list(
                    "id", flat=True
                )[:batch_size]
            )

        for order_id in order_ids:
            result = handler(order_id)
            if result.success:
                processed += 1
    finally:
        cache.delete(lock_key)

    return processed


@shared_task(name="apps.transit.tasks.sweep_payment_timeouts_task")
def sweep_payment_timeouts_task() -> int:
    """
    Expire ``payment_pending`` orders whose ``payment_expires_at`` has elapsed.
    """
    order_model = get_transit_order_model()
    now = timezone.now()
    qs = order_model.available_objects.filter(
        status=OrderStatus.PAYMENT_PENDING,
        payment_expires_at__lte=now,
    ).order_by("payment_expires_at")
    return _run_timeout_sweep("payment_timeouts", qs, OrderService.expire_payment)


@shared_task(name="apps.transit.tasks.sweep_request_timeouts_task")
def sweep_request_timeouts_task() -> int:
    """
    Expire ``requested`` orders whose ``request_expires_at`` has elapsed.
    """
    order_model = get_transit_order_model()
    now = timezone.now()
    qs = order_model.available_objects.filter(
        status=OrderStatus.REQUESTED,
        request_expires_at__lte=now,
    ).order_by("request_expires_at")
    return _run_timeout_sweep("request_timeouts", qs, OrderService.expire_request)


@shared_task(name="apps.transit.tasks.sweep_payment_overdue_task")
def sweep_payment_overdue_task() -> int:
    """
    Cancel ``accepted`` ``pay_after_accept`` orders whose ``payment_due_at`` elapsed.
    """
    order_model = get_transit_order_model()
    now = timezone.now()
    qs = order_model.available_objects.filter(
        status=OrderStatus.ACCEPTED,
        payment_timing=PaymentTiming.PAY_AFTER_ACCEPT,
        payment_due_at__lte=now,
    ).order_by("payment_due_at")
    return _run_timeout_sweep(
        "payment_overdue", qs, OrderService.expire_payment_overdue
    )


@shared_task(name="apps.transit.tasks.fetch_route_suggestions_task")
def fetch_route_suggestions_task(
    job_id: str,
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    profile: str,
    limit: int = 3,
) -> dict[str, Any]:
    """
    Fetch missing route suggestions from the configured backend and store state in Redis.

    Side effects:
        Persists fetched ``TransitRoute`` rows, queues ``RouteProviderLog``, and
        writes ``ready`` or ``failed`` job payload to ``cache`` with TTL
        ``app_settings.ROUTE_JOB_TTL_SECONDS``.
    """
    LOGGER.info(
        "Fetching route suggestions job_id=%s profile=%s limit=%s",
        job_id,
        profile,
        limit,
    )
    origin = Point(origin_lng, origin_lat, srid=4326)
    destination = Point(dest_lng, dest_lat, srid=4326)
    cache_key = route_job_cache_key(job_id)

    integration_model = get_integration_model()
    try:
        service = RoutingService(integration=app_settings.ROUTING_INTEGRATION_KEY)
        suggestions = service.suggest_routes(
            get_transit_route_model(),
            origin,
            destination,
            backend_class=app_settings.ROUTING_BACKEND,
            backend_kwargs={
                "base_url": app_settings.ORS_BASE_URL,
                "default_profile": app_settings.ORS_PROFILE,
                "timeout_s": app_settings.ORS_TIMEOUT_SECONDS,
            },
            radius_m=app_settings.ROUTE_MATCH_RADIUS_M,
            profile=profile,
            expire_after_seconds=app_settings.EXPIRE_ROUTE_AFTER_SECONDS,
            full_start_tolerance=app_settings.FULL_START_TOLERANCE,
            full_end_tolerance=app_settings.FULL_END_TOLERANCE,
            limit=limit,
            log_key="transit.route_provider_log",
        )
        payload: dict[str, Any] = {
            "status": "ready",
            "job_id": job_id,
            "routes": [serialize_route_suggestion(item) for item in suggestions],
            "detail": "",
        }
    except (
        RoutingError,
        integration_model.DoesNotExist,
        ValueError,
        SecurityError,
    ) as exc:
        LOGGER.warning("Route suggestion job failed job_id=%s error=%s", job_id, exc)
        payload = {
            "status": "failed",
            "job_id": job_id,
            "routes": [],
            "detail": str(exc),
        }

    cache.set(cache_key, payload, timeout=app_settings.ROUTE_JOB_TTL_SECONDS)
    return payload
