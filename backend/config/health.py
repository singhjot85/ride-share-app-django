"""
Host-specific health-check probes registered with ``core.config.health``.
"""

from __future__ import annotations

import time
import typing

import requests
from django.conf import settings

from apps.transit import app_settings as transit_settings

if typing.TYPE_CHECKING:
    from core.config.health import ServiceCheckResult

_PHOTON_INTERNAL_BASE_URL = "http://photon:2322"
_HTTP_TIMEOUT_SECONDS = 1.5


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


def check_address_service() -> ServiceCheckResult:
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

    elapsed_ms = round((time.monotonic() - start) * 1000, 2)
    return {"status": "ok", "url": base_url, "latency_ms": elapsed_ms}
