"""
OpenRouteService GeoJSON parsers for supported routing profiles.
"""

from __future__ import annotations

from typing import Any

from core.utils.registry.class_registry import auto_register
from django.contrib.gis.geos import LineString

from apps.transit.services.routing_service.exceptions import RoutingProviderError
from apps.transit.services.routing_service.parsers.base import BaseRouteParser
from apps.transit.services.routing_service.registry import openroute_parser_registry


class ORSGeoJSONParser(BaseRouteParser):
    """
    Parse OpenRouteService GeoJSON FeatureCollection responses into route dicts.
    """

    def parse_feature(self, feature: object, provider_name: str) -> dict[str, Any]:
        """
        Validate and convert one GeoJSON feature into a normalized route dictionary.
        """
        if not isinstance(feature, dict):
            raise RoutingProviderError(
                "Invalid feature entry in OpenRouteService response."
            )

        geometry = feature.get("geometry")
        properties = feature.get("properties")
        if not isinstance(geometry, dict) or geometry.get("type") != "LineString":
            raise RoutingProviderError(
                "OpenRouteService feature missing LineString geometry."
            )

        coords = geometry.get("coordinates")
        if not isinstance(coords, list) or len(coords) < 2:
            raise RoutingProviderError(
                "OpenRouteService LineString must have >= 2 coords."
            )

        summary = properties.get("summary") if isinstance(properties, dict) else None
        if not isinstance(summary, dict):
            raise RoutingProviderError(
                "OpenRouteService feature missing summary metrics."
            )

        distance_m = int(round(float(summary["distance"])))
        duration_s = int(round(float(summary["duration"])))
        if distance_m <= 0:
            raise RoutingProviderError(
                "OpenRouteService returned non-positive distance."
            )

        points = [(float(pt[0]), float(pt[1])) for pt in coords]
        return {
            "path": LineString(points, srid=4326),
            "distance_m": distance_m,
            "duration_s": max(duration_s, 0),
            "provider": provider_name,
        }

    def parse(
        self,
        payload: dict[str, object],
        provider_name: str,
    ) -> list[dict[str, Any]]:
        """
        Parse every feature in an OpenRouteService GeoJSON FeatureCollection.

        Raises:
            RoutingProviderError: If features are missing or metrics are malformed.
        """
        features = payload.get("features")
        if not isinstance(features, list) or not features:
            raise RoutingProviderError("OpenRouteService returned no routes.")
        try:
            return [self.parse_feature(feature, provider_name) for feature in features]
        except (KeyError, TypeError, ValueError) as exc:
            raise RoutingProviderError(
                f"Malformed OpenRouteService response metrics: {exc}"
            ) from exc


@auto_register(openroute_parser_registry, key="driving-hgv")
class DrivingHGVParser(ORSGeoJSONParser):
    """
    Parser for OpenRouteService ``driving-hgv`` directions responses.
    """

    profile = "driving-hgv"
