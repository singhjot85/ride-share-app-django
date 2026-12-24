"""
Lightweight health-check endpoint with staff-only dependency diagnostics.

TODO: Liftoff this health-check endpoint into core-common-django-apps so all
host projects share a standard ``/api/health/`` route on public and tenant schemas.
"""

from __future__ import annotations

import time
import typing
from typing import TypedDict

import requests
from core.apps.scheduling.celery import app as celery_app
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django_celery_beat.models import PeriodicTask
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.transit import app_settings as transit_settings

if typing.TYPE_CHECKING:
    from rest_framework.request import Request

_HEALTH_CACHE_KEY = "health_check:ping"
_PHOTON_INTERNAL_BASE_URL = "http://photon:2322"
_HTTP_TIMEOUT_SECONDS = 1.5
_CELERY_PING_TIMEOUT_SECONDS = 1.0


class ServiceCheckResult(TypedDict, total=False):
    """
    Shape of a single dependency health check result.
    """

    status: str
    latency_ms: float
    detail: str
    workers: list[str]
    enabled_tasks: int
    last_run_at: str | None
    url: str


def _is_staff_user(user: object) -> bool:
    """
    Return True only for authenticated staff or superuser accounts.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(
        getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)
    )


def _check_database() -> ServiceCheckResult:
    """
    Verify database connectivity with a trivial ``SELECT 1`` query.
    """
    start = time.monotonic()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
    return {"status": "ok", "latency_ms": _elapsed_ms(start)}


def _check_cache() -> ServiceCheckResult:
    """
    Verify the default cache backend (Valkey/Redis) accepts reads and writes.
    """
    start = time.monotonic()
    try:
        cache.set(_HEALTH_CACHE_KEY, "ok", timeout=10)
        value = cache.get(_HEALTH_CACHE_KEY)
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
    if value != "ok":
        return {"status": "error", "detail": "cache round-trip mismatch"}
    return {"status": "ok", "latency_ms": _elapsed_ms(start)}


def _check_broker() -> ServiceCheckResult:
    """
    Verify connectivity to the configured Celery message broker.
    """
    start = time.monotonic()
    try:
        with celery_app.connection_for_read() as conn:
            conn.ensure_connection(max_retries=1, timeout=_HTTP_TIMEOUT_SECONDS)
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
    return {"status": "ok", "latency_ms": _elapsed_ms(start)}


def _check_celery_worker() -> ServiceCheckResult:
    """
    Ping active Celery workers with a short timeout.
    """
    start = time.monotonic()
    try:
        replies = celery_app.control.inspect(
            timeout=_CELERY_PING_TIMEOUT_SECONDS
        ).ping()
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
    if not replies:
        return {"status": "unavailable", "detail": "no workers responded"}
    return {
        "status": "ok",
        "latency_ms": _elapsed_ms(start),
        "workers": sorted(replies.keys()),
    }


def _check_celery_beat() -> ServiceCheckResult:
    """
    Report Celery Beat scheduler state from ``django_celery_beat`` tables.
    """
    try:
        enabled_qs = PeriodicTask.objects.filter(enabled=True)
        enabled_count = enabled_qs.count()
        latest = (
            enabled_qs.exclude(last_run_at__isnull=True)
            .order_by("-last_run_at")
            .values_list("last_run_at", flat=True)
            .first()
        )
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
    return {
        "status": "ok",
        "enabled_tasks": enabled_count,
        "last_run_at": latest.isoformat() if latest else None,
    }


def _resolve_photon_base_url() -> str:
    """
    Resolve the active Photon address-service URL for server-side probing.
    """
    if transit_settings.ENABLE_PUBLIC_PHOTON:
        return str(transit_settings.PUBLIC_PHOTON_URL).rstrip("/")
    local_url = str(settings.LOCAL_PHOTON_URL).strip()
    if local_url.startswith("/"):
        return _PHOTON_INTERNAL_BASE_URL
    return local_url.rstrip("/")


def _check_address_service() -> ServiceCheckResult:
    """
    Probe the configured Photon address-suggestion service with a short timeout.
    """
    base_url = _resolve_photon_base_url()
    probe_url = f"{base_url}/api?q=delhi&limit=1"
    start = time.monotonic()
    try:
        response = requests.get(probe_url, timeout=_HTTP_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.RequestException as exc:
        return {"status": "unavailable", "url": base_url, "detail": str(exc)}
    return {"status": "ok", "url": base_url, "latency_ms": _elapsed_ms(start)}


def _elapsed_ms(start: float) -> float:
    """
    Convert a ``time.monotonic()`` start timestamp to rounded milliseconds.
    """
    return round((time.monotonic() - start) * 1000, 2)


def collect_service_checks() -> dict[str, ServiceCheckResult]:
    """
    Run all backend dependency checks and return their individual statuses.
    """
    return {
        "database": _check_database(),
        "cache": _check_cache(),
        "broker": _check_broker(),
        "celery_worker": _check_celery_worker(),
        "celery_beat": _check_celery_beat(),
        "address_service": _check_address_service(),
    }


def _overall_status(checks: dict[str, ServiceCheckResult]) -> str:
    """
    Compute aggregate health status from core required dependencies.
    """
    required = ("database", "cache", "broker")
    if all(checks[name]["status"] == "ok" for name in required):
        return "ok"
    return "degraded"


class HealthCheckView(APIView):
    """
    Health-check endpoint for container probes and staff service diagnostics.

    Permissions: AllowAny.

    - Unauthenticated and non-staff callers receive ``{"status": "ok"}``.
    - Authenticated staff/superusers additionally receive ``services`` stats
      covering database, cache, broker, Celery worker, Celery Beat, and Photon.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request: "Request") -> Response:
        """
        Return basic liveness or detailed staff-only dependency status.
        """
        if not _is_staff_user(request.user):
            return Response({"status": "ok"}, status=status.HTTP_200_OK)

        checks = collect_service_checks()
        return Response(
            {
                "status": _overall_status(checks),
                "services": checks,
            },
            status=status.HTTP_200_OK,
        )
