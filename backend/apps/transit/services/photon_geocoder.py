"""
Server-side Photon geocoder client and GeoJSON normalization helpers.
"""

from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any

import requests
from django.conf import settings

from apps.transit import app_settings

if TYPE_CHECKING:
    from collections.abc import Mapping

logger = logging.getLogger(__name__)

PHOTON_SEARCH_LIMIT = 8
PHOTON_SEARCH_TIMEOUT_SECONDS = 5
DEFAULT_LOCAL_PHOTON_SERVER_URL = "http://photon:2322"


def _clean_text(value: Any) -> str:
    """Return a stripped string representation, or an empty string for blanks."""
    if value is None:
        return ""
    return str(value).strip()


def _first_property(properties: Mapping[str, Any], *keys: str) -> str:
    """Return the first non-empty string property among ``keys``."""
    for key in keys:
        value = _clean_text(properties.get(key))
        if value:
            return value
    return ""


def resolve_photon_base_url() -> str:
    """Resolve the Photon base URL reachable from the Django server process."""
    if app_settings.ENABLE_PUBLIC_PHOTON:
        return str(app_settings.PUBLIC_PHOTON_URL).strip()

    server_url = _clean_text(getattr(settings, "LOCAL_PHOTON_SERVER_URL", ""))
    if server_url:
        return server_url

    local_url = _clean_text(getattr(settings, "LOCAL_PHOTON_URL", "/photon/"))
    if local_url.startswith(("http://", "https://")):
        return local_url

    return DEFAULT_LOCAL_PHOTON_SERVER_URL


def normalize_photon_feature(feature: Any) -> dict[str, Any] | None:
    """Convert one Photon GeoJSON feature into an address-shaped suggestion."""
    if not isinstance(feature, dict):
        return None
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        return None
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
        return None
    try:
        longitude = float(coordinates[0])
        latitude = float(coordinates[1])
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        return None

    properties = feature.get("properties")
    if not isinstance(properties, dict):
        properties = {}

    countrycode = _clean_text(properties.get("countrycode")).upper()
    if countrycode and countrycode != "IN":
        return None

    name = _clean_text(properties.get("name"))
    street = _clean_text(properties.get("street"))
    housenumber = _clean_text(properties.get("housenumber"))
    street_line = " ".join(part for part in (housenumber, street) if part)

    city = _first_property(
        properties,
        "city",
        "town",
        "village",
        "municipality",
        "locality",
    )
    if not city and _clean_text(properties.get("osm_key")) == "place":
        city = name
    if not city:
        city = _first_property(properties, "county") or name

    address_line_1 = street_line or name or city
    if not address_line_1:
        return None

    osm_type = _clean_text(properties.get("osm_type"))
    osm_id = _clean_text(properties.get("osm_id"))
    if osm_type and osm_id:
        geocoder_place_id = f"{osm_type}:{osm_id}"
    else:
        geocoder_place_id = osm_id

    return {
        "id": None,
        "name": name or street or address_line_1,
        "address_line_1": address_line_1,
        "address_line_2": "",
        "city": city or address_line_1,
        "state": _clean_text(properties.get("state")),
        "postal_code": _clean_text(properties.get("postcode")),
        "country": "IN",
        "latitude": latitude,
        "longitude": longitude,
        "geocoder_place_id": geocoder_place_id,
    }


def search_photon_places(
    query: str,
    *,
    limit: int = PHOTON_SEARCH_LIMIT,
) -> list[dict[str, Any]]:
    """Query Photon for Indian place suggestions, returning an empty list on failure."""
    query = query.strip()
    if not query or limit <= 0:
        return []

    url = f"{resolve_photon_base_url().rstrip('/')}/api"
    params = {
        "q": query,
        "countrycode": "IN",
        "limit": limit,
        "lang": "en",
    }
    try:
        response = requests.request(
            method="GET",
            url=url,
            params=params,
            timeout=PHOTON_SEARCH_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Photon place search failed for query %r: %s", query, exc)
        return []

    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        logger.warning("Photon place search returned an invalid payload.")
        return []

    places: list[dict[str, Any]] = []
    for feature in features:
        place = normalize_photon_feature(feature)
        if place is not None:
            places.append(place)
        if len(places) >= limit:
            break
    return places


def merge_place_suggestions(
    saved: list[dict[str, Any]],
    provider: list[dict[str, Any]],
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Combine saved-address results with provider suggestions, preferring saved rows."""
    merged = list(saved)
    seen_place_ids = {
        _clean_text(item.get("geocoder_place_id"))
        for item in saved
        if _clean_text(item.get("geocoder_place_id"))
    }
    for place in provider:
        place_id = _clean_text(place.get("geocoder_place_id"))
        if place_id and place_id in seen_place_ids:
            continue
        if place_id:
            seen_place_ids.add(place_id)
        merged.append(place)
        if len(merged) >= limit:
            break
    return merged[:limit]
