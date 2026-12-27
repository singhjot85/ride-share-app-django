"""
Unit, PostGIS, and API tests for TransitRoute, RouteProviderLog, RoutingService, and ORS backend.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
import requests
from core.apps.crm import get_customer_model
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from django.contrib.gis.geos import LineString, Point
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.transit import (
    app_settings,
    get_route_provider_log_model,
    get_transit_route_model,
    get_transit_trip_model,
)
from apps.transit.factories import (
    RouteProviderLogFactory,
    TransitAddressFactory,
    TransitRouteFactory,
    VehicleFactory,
)
from apps.transit.services.routing_service import (
    RouteMismatchError,
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingProviderError,
    RoutingService,
    openroute_parser_registry,
)
from apps.transit.services.routing_service.backends.openrouteservice import (
    OpenRouteServiceBackend,
)
from apps.transit.services.routing_service.parsers import DrivingHGVParser
from apps.users.factories import UserFactory

TransitRoute = get_transit_route_model()
RouteProviderLog = get_route_provider_log_model()
TransitTrip = get_transit_trip_model()

# Roughly straight west-to-east corridor along 28.6139N (A -> B -> C -> D).
POINT_A = Point(77.2090, 28.6139, srid=4326)
POINT_B = Point(77.3090, 28.6139, srid=4326)
POINT_C = Point(77.4090, 28.6139, srid=4326)
POINT_D = Point(77.5090, 28.6139, srid=4326)
CORRIDOR_ABCD = LineString(
    POINT_A.coords,
    POINT_B.coords,
    POINT_C.coords,
    POINT_D.coords,
    srid=4326,
)

SAMPLE_ORS_RESPONSE: dict[str, object] = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    list(POINT_A.coords),
                    list(POINT_B.coords),
                    list(POINT_C.coords),
                    list(POINT_D.coords),
                ],
            },
            "properties": {
                "summary": {
                    "distance": 29300.0,
                    "duration": 2400.0,
                }
            },
        }
    ],
}


def _create_role_customer(
    *, is_driver: bool = False, is_shipper: bool = False, suffix: str = "1"
):
    """
    Create a user and linked CRM customer with the requested role flags.
    """
    user = UserFactory(
        username=f"route_user_{suffix}",
        phone_number=f"+91991100{suffix.zfill(4)}",
        is_driver=is_driver,
        is_shipper=is_shipper,
    )
    UserCustomerAdapter().create(user)
    customer = get_customer_model().available_objects.get(user=user)
    return user, customer


@pytest.mark.django_db
class TestRouteModelsAppendOnly:
    """
    Verify append-only guarantees and default expiry on TransitRoute and RouteProviderLog.
    """

    def test_transit_route_populates_default_expires_on(self):
        """TransitRoute sets expires_on from EXPIRE_ROUTE_AFTER_SECONDS when omitted."""
        before = timezone.now()
        route = TransitRouteFactory(expires_on=None)

        expected_min = before + timedelta(
            seconds=app_settings.EXPIRE_ROUTE_AFTER_SECONDS - 5
        )
        assert route.expires_on >= expected_min

    def test_transit_route_rejects_update_and_delete(self):
        """TransitRoute raises ValidationError on update and delete."""
        route = TransitRouteFactory()

        route.distance_m = 12345
        with pytest.raises(ValidationError, match="append-only"):
            route.save()

        with pytest.raises(ValidationError, match="append-only"):
            route.delete()

    def test_route_provider_log_rejects_update_and_delete(self):
        """RouteProviderLog raises ValidationError on update and delete."""
        log = RouteProviderLogFactory()

        log.message = "mutated"
        with pytest.raises(ValidationError, match="append-only"):
            log.save()

        with pytest.raises(ValidationError, match="append-only"):
            log.delete()


class TestORSParserAndBackend:
    """
    Verify parser registry lookup, dict output, and HttpBackendMixin integration.
    """

    def test_driving_hgv_parser_is_registered(self):
        """DrivingHGVParser auto-registers in openroute_parser_registry."""
        assert openroute_parser_registry.get("driving-hgv") is DrivingHGVParser

    def test_parser_returns_normalized_dicts(self):
        """DrivingHGVParser returns normalized dicts with LineString and metrics."""
        parsed = DrivingHGVParser().parse(SAMPLE_ORS_RESPONSE, "openrouteservice")

        assert len(parsed) == 1
        assert isinstance(parsed[0]["path"], LineString)
        assert parsed[0]["distance_m"] == 29300
        assert parsed[0]["duration_s"] == 2400
        assert parsed[0]["provider"] == "openrouteservice"

    def test_parser_rejects_missing_summary(self):
        """DrivingHGVParser raises RoutingProviderError when summary is absent."""
        bad_payload: dict[str, object] = {
            "features": [
                {
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[77.2, 28.6], [77.3, 28.6]],
                    },
                    "properties": {},
                }
            ]
        }

        with pytest.raises(RoutingProviderError, match="summary"):
            DrivingHGVParser().parse(bad_payload, "openrouteservice")

    def test_backend_requires_api_key(self):
        """OpenRouteServiceBackend rejects blank API keys on init."""
        with pytest.raises(RoutingConfigurationError, match="api_key"):
            OpenRouteServiceBackend(
                base_url="https://api.heigit.org/openrouteservice",
                api_key="   ",
            )

    def test_backend_posts_with_auth_header(self):
        """OpenRouteServiceBackend injects Authorization header and parses response."""
        fake_response = MagicMock()
        fake_response.json.return_value = SAMPLE_ORS_RESPONSE
        fake_response.raise_for_status.return_value = None

        backend = OpenRouteServiceBackend(
            base_url="https://api.heigit.org/openrouteservice",
            api_key="test-ors-key",  # pragma: allowlist secret
            timeout_s=7,
        )
        with patch(
            "apps.transit.services.routing_service.backends.http.requests.request",
            return_value=fake_response,
        ) as mock_req:
            routes = backend.fetch_routes(
                POINT_A, POINT_D, profile="driving-hgv", limit=1
            )

        assert len(routes) == 1
        call_kwargs = mock_req.call_args.kwargs
        assert call_kwargs["method"] == "POST"
        assert call_kwargs["headers"]["Authorization"] == "test-ors-key"
        assert call_kwargs["timeout"] == 7
        assert call_kwargs["url"].endswith("/v2/directions/driving-hgv/geojson")
        assert "alternative_routes" not in call_kwargs["json"]

    def test_backend_requests_alternative_routes_when_limit_exceeds_one(self):
        """OpenRouteServiceBackend requests up to three alternatives via target_count."""
        two_features = {
            "type": "FeatureCollection",
            "features": [
                SAMPLE_ORS_RESPONSE["features"][0],
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [list(POINT_A.coords), list(POINT_D.coords)],
                    },
                    "properties": {
                        "summary": {"distance": 31000.0, "duration": 2600.0}
                    },
                },
            ],
        }
        fake_response = MagicMock()
        fake_response.json.return_value = two_features
        fake_response.raise_for_status.return_value = None

        backend = OpenRouteServiceBackend(
            base_url="https://api.heigit.org/openrouteservice",
            api_key="test-ors-key",  # pragma: allowlist secret
        )
        with patch(
            "apps.transit.services.routing_service.backends.http.requests.request",
            return_value=fake_response,
        ) as mock_req:
            routes = backend.fetch_routes(
                POINT_A, POINT_D, profile="driving-hgv", limit=5
            )

        assert len(routes) == 2
        payload = mock_req.call_args.kwargs["json"]
        assert payload["alternative_routes"] == {
            "target_count": 3,
            "weight_factor": 1.4,
            "share_factor": 0.6,
        }

    def test_backend_falls_back_to_primary_route_on_long_route_error(self):
        """ORS error 2004 retries without alternatives and returns the primary route."""
        error_response = MagicMock()
        error_response.status_code = 400
        error_response.json.return_value = {
            "error": {"code": 2004, "message": "too long"}
        }
        error_response.raise_for_status.side_effect = requests.HTTPError(
            response=error_response
        )
        ok_response = MagicMock()
        ok_response.json.return_value = SAMPLE_ORS_RESPONSE
        ok_response.raise_for_status.return_value = None

        backend = OpenRouteServiceBackend(
            base_url="https://api.heigit.org/openrouteservice",
            api_key="test-ors-key",  # pragma: allowlist secret
        )
        with patch(
            "apps.transit.services.routing_service.backends.http.requests.request",
            side_effect=[error_response, ok_response],
        ) as mock_req:
            routes = backend.fetch_routes(
                POINT_A, POINT_D, profile="driving-hgv", limit=3
            )

        assert len(routes) == 1
        assert mock_req.call_count == 2
        first_payload = mock_req.call_args_list[0].kwargs["json"]
        second_payload = mock_req.call_args_list[1].kwargs["json"]
        assert "alternative_routes" in first_payload
        assert "alternative_routes" not in second_payload

    def test_backend_synthesizes_detour_alternatives_for_long_routes(self):
        """Long-route fallback adds distinct routes via offset detour waypoints."""
        error_response = MagicMock()
        error_response.status_code = 400
        error_response.json.return_value = {
            "error": {"code": 2004, "message": "too long"}
        }
        error_response.raise_for_status.side_effect = requests.HTTPError(
            response=error_response
        )

        def _response(midpoint: list[float], distance: float) -> MagicMock:
            feature = {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [POINT_A.x, POINT_A.y],
                        midpoint,
                        [POINT_D.x, POINT_D.y],
                    ],
                },
                "properties": {
                    "summary": {"distance": distance, "duration": distance / 20}
                },
            }
            resp = MagicMock()
            resp.json.return_value = {
                "type": "FeatureCollection",
                "features": [feature],
            }
            resp.raise_for_status.return_value = None
            return resp

        primary = _response([76.0, 27.0], 250_000.0)
        first_detour = _response([76.4, 27.6], 270_000.0)
        second_detour = _response([75.6, 26.5], 280_000.0)

        backend = OpenRouteServiceBackend(
            base_url="https://api.heigit.org/openrouteservice",
            api_key="test-ors-key",  # pragma: allowlist secret
        )
        with patch(
            "apps.transit.services.routing_service.backends.http.requests.request",
            side_effect=[error_response, primary, first_detour, second_detour],
        ) as mock_req:
            routes = backend.fetch_routes(
                POINT_A, POINT_D, profile="driving-hgv", limit=3
            )

        assert len(routes) == 3
        assert [route["distance_m"] for route in routes] == [
            250_000,
            270_000,
            280_000,
        ]
        assert mock_req.call_count == 4
        for detour_call in mock_req.call_args_list[2:]:
            detour_payload = detour_call.kwargs["json"]
            assert "alternative_routes" not in detour_payload
            coordinates = detour_payload["coordinates"]
            assert len(coordinates) == 3
            assert coordinates[0] == [POINT_A.x, POINT_A.y]
            assert coordinates[2] == [POINT_D.x, POINT_D.y]

    def test_backend_keeps_primary_when_detour_candidates_fail(self):
        """Failed detour candidates are skipped and the primary route is kept."""
        error_response = MagicMock()
        error_response.status_code = 400
        error_response.json.return_value = {
            "error": {"code": 2004, "message": "too long"}
        }
        error_response.raise_for_status.side_effect = requests.HTTPError(
            response=error_response
        )
        detour_error = MagicMock()
        detour_error.status_code = 404
        detour_error.json.return_value = {
            "error": {"code": 2010, "message": "unroutable"}
        }
        detour_error.raise_for_status.side_effect = requests.HTTPError(
            response=detour_error
        )
        primary = MagicMock()
        primary.json.return_value = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [POINT_A.x, POINT_A.y],
                            [76.0, 27.0],
                            [POINT_D.x, POINT_D.y],
                        ],
                    },
                    "properties": {
                        "summary": {"distance": 250_000.0, "duration": 12_000.0}
                    },
                }
            ],
        }
        primary.raise_for_status.return_value = None

        backend = OpenRouteServiceBackend(
            base_url="https://api.heigit.org/openrouteservice",
            api_key="test-ors-key",  # pragma: allowlist secret
        )
        with patch(
            "apps.transit.services.routing_service.backends.http.requests.request",
            side_effect=[error_response, primary] + [detour_error] * 6,
        ) as mock_req:
            routes = backend.fetch_routes(
                POINT_A, POINT_D, profile="driving-hgv", limit=3
            )

        assert len(routes) == 1
        assert routes[0]["distance_m"] == 250_000
        assert mock_req.call_count == 8


@pytest.mark.django_db
class TestRoutingServicePostGIS:
    """
    Verify PostGIS directional matching, sub-path slicing, expiry, and cache-miss logging.
    """

    def test_slices_subpath_b_to_c_from_cached_abcd(self):
        """Requesting B -> C on cached A -> B -> C -> D returns only the B -> C slice."""
        route = TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
            distance_m=29300,
            duration_s=2400,
        )

        suggestions = RoutingService().find_cached_routes(
            TransitRoute,
            POINT_B,
            POINT_C,
            radius_m=500,
            profile="driving-hgv",
        )

        assert len(suggestions) == 1
        item = suggestions[0]
        assert item.route_id == str(route.pk)
        assert item.is_sliced is True
        assert item.source == "cache"
        assert item.distance_m < route.distance_m
        assert item.duration_s < route.duration_s
        assert abs(item.path.coords[0][0] - POINT_B.x) < 0.005
        assert abs(item.path.coords[-1][0] - POINT_C.x) < 0.005

    def test_rejects_reverse_direction_c_to_b(self):
        """Requesting C -> B does not match a cached A -> B -> C -> D route."""
        TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
        )

        suggestions = RoutingService().find_cached_routes(
            TransitRoute,
            POINT_C,
            POINT_B,
            radius_m=500,
            profile="driving-hgv",
        )

        assert suggestions == []

    def test_ignores_expired_cached_route(self):
        """Expired TransitRoute rows are excluded from cache lookups."""
        TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
            expires_on=timezone.now() - timedelta(minutes=1),
        )

        suggestions = RoutingService().find_cached_routes(
            TransitRoute,
            POINT_A,
            POINT_D,
            radius_m=500,
            profile="driving-hgv",
        )

        assert suggestions == []

    def test_cache_miss_fetches_persists_and_logs(self):
        """Cache miss calls backend, saves TransitRoute, and creates RouteProviderLog."""
        fake_backend = MagicMock()
        fake_backend.provider_name = "openrouteservice"
        fake_backend.fetch_routes.return_value = [
            {
                "path": CORRIDOR_ABCD,
                "distance_m": 29300,
                "duration_s": 2400,
                "provider": "openrouteservice",
            }
        ]

        with patch(
            "apps.transit.services.routing_service.service.queue_service_log"
        ) as mock_log:
            suggestions = RoutingService().suggest_routes(
                TransitRoute,
                POINT_A,
                POINT_D,
                backend=fake_backend,
                radius_m=500,
                profile="driving-hgv",
                expire_after_seconds=3600,
                log_key="transit.route_provider_log",
            )

        assert len(suggestions) == 1
        assert suggestions[0].source == "provider"
        assert TransitRoute.available_objects.filter(
            pk=suggestions[0].route_id
        ).exists()
        fake_backend.fetch_routes.assert_called_once_with(
            POINT_A, POINT_D, profile="driving-hgv", limit=3
        )
        log_input = mock_log.call_args.kwargs["input_data"]
        assert log_input.request_payload["limit"] == 3

    def test_slice_route_for_trip_raises_for_missing_or_reversed(self):
        """slice_route_for_trip raises RouteNotFoundError and RouteMismatchError."""
        route = TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
        )

        with pytest.raises(RouteNotFoundError):
            RoutingService().slice_route_for_trip(
                TransitRoute,
                uuid.uuid4(),
                POINT_B,
                POINT_C,
                radius_m=500,
            )

        with pytest.raises(RouteMismatchError):
            RoutingService().slice_route_for_trip(
                TransitRoute,
                route.pk,
                POINT_C,
                POINT_B,
                radius_m=500,
            )


@pytest.mark.django_db
class TestRoutingAPI:
    """
    Verify /api/transit/v1/routes/suggest/ and optional route_id slicing on trip create.
    """

    def test_suggest_permissions_and_cache_hit(self):
        """Shippers get 403; drivers get sliced cached route even without ORS credentials."""
        driver_user, _ = _create_role_customer(is_driver=True, suffix="901")
        shipper_user, _ = _create_role_customer(is_shipper=True, suffix="902")
        addr_b = TransitAddressFactory(point=POINT_B)
        addr_c = TransitAddressFactory(point=POINT_C)
        route = TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
            distance_m=29300,
            duration_s=2400,
        )

        shipper_client = APIClient()
        shipper_client.force_authenticate(user=shipper_user)
        denied = shipper_client.post(
            "/api/transit/v1/routes/suggest/",
            {"origin_id": str(addr_b.pk), "destination_id": str(addr_c.pk)},
            format="json",
        )
        assert denied.status_code == 403

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        res = driver_client.post(
            "/api/transit/v1/routes/suggest/",
            {"origin_id": str(addr_b.pk), "destination_id": str(addr_c.pk)},
            format="json",
        )

        assert res.status_code == 200
        routes = res.json()["routes"]
        assert len(routes) == 1
        assert routes[0]["route_id"] == str(route.pk)
        assert routes[0]["is_sliced"] is True
        assert routes[0]["source"] == "cache"
        assert routes[0]["path"]["type"] == "LineString"

    def test_suggest_returns_503_on_miss_without_api_key(self):
        """Cache miss returns 503 when no active openrouteservice integration credentials exist."""
        driver_user, _ = _create_role_customer(is_driver=True, suffix="903")
        addr_a = TransitAddressFactory(point=POINT_A)
        addr_d = TransitAddressFactory(point=POINT_D)

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        res = driver_client.post(
            "/api/transit/v1/routes/suggest/",
            {"origin_id": str(addr_a.pk), "destination_id": str(addr_d.pk)},
            format="json",
        )

        assert res.status_code == 503

    def test_trip_create_with_route_id_slices_path(self):
        """POST /api/transit/v1/trips/ with route_id stores only the B -> C segment."""
        driver_user, driver = _create_role_customer(is_driver=True, suffix="904")
        vehicle = VehicleFactory(owner=driver)
        addr_b = TransitAddressFactory(point=POINT_B)
        addr_c = TransitAddressFactory(point=POINT_C)
        route = TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
            distance_m=29300,
            duration_s=2400,
        )

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        now = timezone.now()
        payload = {
            "vehicle_id": str(vehicle.pk),
            "origin_id": str(addr_b.pk),
            "destination_id": str(addr_c.pk),
            "departure_at": (now + timedelta(hours=2)).isoformat(),
            "eta": (now + timedelta(hours=4)).isoformat(),
            "total_weight_kg": "500.00",
            "price_per_kg": "12.00",
            "route_id": str(route.pk),
        }
        res = driver_client.post(
            "/api/transit/v1/trips/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"route-trip-{uuid.uuid4()}",
        )

        assert res.status_code == 201
        trip = TransitTrip.available_objects.get(pk=res.json()["data"]["trip_id"])
        assert abs(trip.path.coords[0][0] - POINT_B.x) < 0.005
        assert abs(trip.path.coords[-1][0] - POINT_C.x) < 0.005
        assert trip.path.length < CORRIDOR_ABCD.length

    def test_suggest_by_coordinates_cache_hit(self):
        """POST /suggest-by-coordinates/ returns sliced cached route directly."""
        driver_user, _ = _create_role_customer(is_driver=True, suffix="905")
        route = TransitRouteFactory(
            origin=POINT_A,
            destination=POINT_D,
            path=CORRIDOR_ABCD,
            distance_m=29300,
            duration_s=2400,
        )

        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)
        res = driver_client.post(
            "/api/transit/v1/routes/suggest-by-coordinates/",
            {
                "origin": {"latitude": POINT_B.y, "longitude": POINT_B.x},
                "destination": {"latitude": POINT_C.y, "longitude": POINT_C.x},
            },
            format="json",
        )

        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ready"
        assert body["routes"][0]["route_id"] == str(route.pk)
        assert body["routes"][0]["is_sliced"] is True

    def test_suggest_miss_queues_task_and_poll_endpoint(self):
        """Cache miss returns 202 with job_id; poll returns status or 404 for unknown."""
        from core.apps.integrations.factories import (  # noqa: PLC0415
            CredentialsManagerFactory,
            IntegrationFactory,
        )

        from apps.transit.constants import (  # noqa: PLC0415
            TransitCredentialsNameChoices,
            TransitIntegrationKeyChoices,
        )

        creds = CredentialsManagerFactory(
            name=TransitCredentialsNameChoices.OPENROUTESERVICE,
            details={"api_key": "test-ors-key"},  # pragma: allowlist secret
        )
        IntegrationFactory(
            integration_key=TransitIntegrationKeyChoices.OPENROUTESERVICE,
            label="Test ORS",
            credentials=creds,
            is_active=True,
        )
        driver_user, _ = _create_role_customer(is_driver=True, suffix="906")
        driver_client = APIClient()
        driver_client.force_authenticate(user=driver_user)

        with patch("apps.transit.api.views.queue_task") as mock_queue:
            res = driver_client.post(
                "/api/transit/v1/routes/suggest-by-coordinates/",
                {
                    "origin": {"latitude": POINT_A.y, "longitude": POINT_A.x},
                    "destination": {"latitude": POINT_D.y, "longitude": POINT_D.x},
                },
                format="json",
            )

        assert res.status_code == 202
        body = res.json()
        assert body["status"] == "pending"
        job_id = body["job_id"]
        assert len(job_id) == 24
        assert mock_queue.call_count == 1
        # Route jobs must stay re-queueable once their pending cache entry
        # expires or a previous job fails; the task-level idempotency guard
        # would otherwise suppress retries for its full one-hour TTL.
        assert mock_queue.call_args.kwargs["task_config"].short_term is False

        poll = driver_client.get(f"/api/transit/v1/routes/suggest/{job_id}/")
        assert poll.status_code == 200
        assert poll.json()["status"] == "pending"

        missing = driver_client.get(f"/api/transit/v1/routes/suggest/{'0' * 24}/")
        assert missing.status_code == 404

    def test_fetch_route_suggestions_task_stores_ready_and_failed(self):
        """fetch_route_suggestions_task caches ready routes and failed errors."""
        from core.apps.integrations.factories import (  # noqa: PLC0415
            CredentialsManagerFactory,
            IntegrationFactory,
        )
        from django.core.cache import cache  # noqa: PLC0415

        from apps.transit.constants import (  # noqa: PLC0415
            TransitCredentialsNameChoices,
            TransitIntegrationKeyChoices,
        )
        from apps.transit.tasks import fetch_route_suggestions_task  # noqa: PLC0415
        from apps.transit.utils import route_job_cache_key  # noqa: PLC0415

        creds = CredentialsManagerFactory(
            name=TransitCredentialsNameChoices.OPENROUTESERVICE,
            details={"api_key": "test-ors-key"},  # pragma: allowlist secret
        )
        IntegrationFactory(
            integration_key=TransitIntegrationKeyChoices.OPENROUTESERVICE,
            label="Task ORS",
            credentials=creds,
            is_active=True,
            mock=False,
        )

        fake_backend = MagicMock()
        fake_backend.provider_name = "openrouteservice"
        fake_backend.fetch_routes.return_value = [
            {
                "path": CORRIDOR_ABCD,
                "distance_m": 29300,
                "duration_s": 2400,
                "provider": "openrouteservice",
            }
        ]
        job_id = "a" * 24
        with patch(
            "apps.transit.tasks.RoutingService._build_backend",
            return_value=fake_backend,
        ):
            result = fetch_route_suggestions_task(
                job_id, POINT_A.y, POINT_A.x, POINT_D.y, POINT_D.x, "driving-hgv", 3
            )

        assert result["status"] == "ready"
        assert len(result["routes"]) == 1
        assert cache.get(route_job_cache_key(job_id))["status"] == "ready"

        fail_backend = MagicMock()
        fail_backend.provider_name = "openrouteservice"
        fail_backend.fetch_routes.side_effect = RoutingProviderError("boom")
        fail_job_id = "b" * 24
        with patch(
            "apps.transit.tasks.RoutingService._build_backend",
            return_value=fail_backend,
        ):
            fail_result = fetch_route_suggestions_task(
                fail_job_id,
                POINT_A.y + 1.0,
                POINT_A.x + 1.0,
                POINT_D.y + 1.0,
                POINT_D.x + 1.0,
                "driving-hgv",
                3,
            )

        assert fail_result["status"] == "failed"
        assert "boom" in fail_result["detail"]
        assert cache.get(route_job_cache_key(fail_job_id))["status"] == "failed"
