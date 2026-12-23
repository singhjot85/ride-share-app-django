"""
Shared utility helpers for Transit routing jobs and backend construction.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any

from django.db import connection
from django.utils.module_loading import import_string

from apps.transit import app_settings

if TYPE_CHECKING:
    from django.contrib.gis.geos import Point


def build_route_job_id(origin: Point, destination: Point, profile: str) -> str:
    """
    Build a deterministic schema-scoped job ID so duplicate route misses coalesce.
    """
    schema_name = getattr(connection, "schema_name", "public") or "public"
    raw = (
        f"{schema_name}:{profile}:"
        f"{origin.y:.4f},{origin.x:.4f}:{destination.y:.4f},{destination.x:.4f}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def route_job_cache_key(job_id: str) -> str:
    """
    Return the Redis cache key storing a route-suggestion job's state.
    """
    schema_name = getattr(connection, "schema_name", "public") or "public"
    return f"{schema_name}:transit:route_job:{job_id}"


def build_routing_backend() -> Any:
    """
    Instantiate the configured routing backend when ``ORS_API_KEY`` is set.
    """
    api_key = (app_settings.ORS_API_KEY or "").strip()
    if not api_key:
        return None
    backend_cls = import_string(app_settings.ROUTING_BACKEND)
    return backend_cls(
        base_url=app_settings.ORS_BASE_URL,
        api_key=api_key,
        default_profile=app_settings.ORS_PROFILE,
        timeout_s=app_settings.ORS_TIMEOUT_SECONDS,
    )


def serialize_route_suggestion(suggestion: Any) -> dict[str, Any]:
    """
    Convert a ``RouteSuggestion`` contract into a JSON-serializable dict for cache.
    """
    return {
        "route_id": suggestion.route_id,
        "path": json.loads(suggestion.path.geojson),
        "distance_m": suggestion.distance_m,
        "duration_s": suggestion.duration_s,
        "is_sliced": suggestion.is_sliced,
        "source": suggestion.source,
        "expires_on": suggestion.expires_on.isoformat(),
        "profile": suggestion.profile,
    }
