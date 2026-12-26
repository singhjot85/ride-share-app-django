"""
Tests for the ``/api/health/`` endpoint.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from apps.users.factories import UserFactory

HEALTH_URL = "/api/health/"


@pytest.mark.django_db
class TestHealthCheckView:
    """Tests for anonymous, non-staff, and staff health-check responses."""

    def test_anonymous_returns_ok_without_services(self, tenant_client):
        """Unauthenticated callers receive a minimal ok response."""
        res = tenant_client.get(HEALTH_URL)

        assert res.status_code == 200
        assert res.json() == {"status": "ok"}

    def test_non_staff_user_returns_ok_without_services(self, tenant_client):
        """Authenticated shippers and drivers do not see internal service stats."""
        shipper = UserFactory(is_shipper=True, is_staff=False)
        tenant_client.force_authenticate(user=shipper)

        res = tenant_client.get(HEALTH_URL)

        assert res.status_code == 200
        assert res.json() == {"status": "ok"}

    def test_staff_user_receives_service_diagnostics(self, tenant_client):
        """Authenticated staff users receive per-service health stats."""
        staff = UserFactory(is_staff=True)
        tenant_client.force_authenticate(user=staff)

        mock_conn = MagicMock()
        mock_cm = MagicMock()
        mock_cm.__enter__.return_value = mock_conn
        mock_cm.__exit__.return_value = False

        mock_inspect = MagicMock()
        mock_inspect.ping.return_value = {"celery@worker-1": {"ok": "pong"}}

        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None

        with (
            patch(
                "core.config.health.celery_app.connection_for_read",
                return_value=mock_cm,
            ),
            patch(
                "core.config.health.celery_app.control.inspect",
                return_value=mock_inspect,
            ),
            patch("config.health.requests.get", return_value=mock_response),
        ):
            res = tenant_client.get(HEALTH_URL)

        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        services = body["services"]
        assert set(services.keys()) == {
            "database",
            "cache",
            "broker",
            "celery_worker",
            "celery_beat",
            "address_service",
        }
        assert services["database"]["status"] == "ok"
        assert services["cache"]["status"] == "ok"
        assert services["broker"]["status"] == "ok"
        assert services["celery_worker"]["status"] == "ok"
        assert services["celery_worker"]["workers"] == ["celery@worker-1"]
        assert services["celery_beat"]["status"] == "ok"
        assert services["address_service"]["status"] == "ok"

    def test_staff_user_sees_degraded_when_broker_fails(self, tenant_client):
        """Broker failure marks overall status degraded while Photon failure does not."""
        staff = UserFactory(is_staff=True)
        tenant_client.force_authenticate(user=staff)

        mock_cm = MagicMock()
        mock_cm.__enter__.side_effect = OSError("broker unreachable")

        mock_inspect = MagicMock()
        mock_inspect.ping.return_value = None

        with (
            patch(
                "core.config.health.celery_app.connection_for_read",
                return_value=mock_cm,
            ),
            patch(
                "core.config.health.celery_app.control.inspect",
                return_value=mock_inspect,
            ),
            patch(
                "config.health.requests.get",
                side_effect=requests.ConnectionError("photon down"),
            ),
        ):
            res = tenant_client.get(HEALTH_URL)

        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "degraded"
        assert body["services"]["broker"]["status"] == "error"
        assert body["services"]["celery_worker"]["status"] == "unavailable"
        assert body["services"]["address_service"]["status"] == "unavailable"
