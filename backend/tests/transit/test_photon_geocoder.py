"""
Tests for server-side Photon address search through the Transit address API.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from rest_framework.test import APIClient

from apps.transit.factories import TransitAddressFactory
from apps.transit.services.photon_geocoder import normalize_photon_feature
from apps.users.factories import UserFactory

SAMPLE_PHOTON_RESPONSE = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [72.8345657, 18.9219661],
            },
            "properties": {
                "osm_id": 255123456,
                "osm_type": "node",
                "osm_key": "tourism",
                "countrycode": "IN",
                "name": "Gateway of India",
                "city": "Mumbai",
                "state": "Maharashtra",
                "postcode": "400021",
            },
        }
    ],
}


def _role_client(*, suffix: str = "401") -> APIClient:
    """Create an authenticated shipper API client."""
    user = UserFactory(
        username=f"photon_user_{suffix}",
        phone_number=f"+91992200{suffix.zfill(4)}",
        is_shipper=True,
    )
    UserCustomerAdapter().create(user)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestAddressFuzzySearchPhoton:
    """Verify fuzzy-search calls Photon from Django and merges saved addresses."""

    def test_returns_saved_addresses_then_backend_photon_results(self):
        """Default search returns matching saved addresses before Photon places."""
        client = _role_client(suffix="401")
        saved = TransitAddressFactory(
            address_line_1="Mumbai Warehouse",
            city="Mumbai",
            state="Maharashtra",
            postal_code="400001",
        )
        fake_response = MagicMock()
        fake_response.json.return_value = SAMPLE_PHOTON_RESPONSE

        with patch(
            "apps.transit.services.photon_geocoder.requests.request",
            return_value=fake_response,
        ) as mock_request:
            response = client.get(
                "/api/transit/v1/addresses/fuzzy-search/", {"q": "Mumbai"}
            )

        assert response.status_code == 200
        body = response.json()
        assert [item["id"] for item in body] == [str(saved.pk), None]
        photon_place = body[1]
        assert photon_place["name"] == "Gateway of India"
        assert photon_place["address_line_1"] == "Gateway of India"
        assert photon_place["city"] == "Mumbai"
        assert photon_place["state"] == "Maharashtra"
        assert photon_place["postal_code"] == "400021"
        assert photon_place["country"] == "IN"
        assert photon_place["latitude"] == pytest.approx(18.9219661)
        assert photon_place["longitude"] == pytest.approx(72.8345657)
        assert photon_place["geocoder_place_id"] == "node:255123456"

        call_kwargs = mock_request.call_args.kwargs
        assert call_kwargs["method"] == "GET"
        assert call_kwargs["url"].endswith("/api")
        assert call_kwargs["params"] == {
            "q": "Mumbai",
            "countrycode": "IN",
            "limit": 8,
            "lang": "en",
        }
        assert call_kwargs["timeout"] == 5

    def test_short_query_skips_photon_request(self):
        """Queries shorter than two characters return an empty list without HTTP."""
        client = _role_client(suffix="402")
        with patch(
            "apps.transit.services.photon_geocoder.requests.request"
        ) as mock_request:
            response = client.get("/api/transit/v1/addresses/fuzzy-search/", {"q": "J"})

        assert response.status_code == 200
        assert response.json() == []
        mock_request.assert_not_called()

    def test_photon_failure_falls_back_to_saved_addresses(self):
        """Provider downtime returns saved-address matches instead of failing."""
        client = _role_client(suffix="403")
        saved = TransitAddressFactory(
            address_line_1="Plot 10, Transport Nagar",
            city="Jaipur",
            state="Rajasthan",
            postal_code="302003",
        )
        with patch(
            "apps.transit.services.photon_geocoder.requests.request",
            side_effect=requests.ConnectionError("Photon unavailable"),
        ):
            response = client.get(
                "/api/transit/v1/addresses/fuzzy-search/", {"q": "Jaipur"}
            )

        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [str(saved.pk)]

    def test_local_only_skips_photon_request(self):
        """The booking page's saved-address lookup can bypass provider calls."""
        client = _role_client(suffix="404")
        saved = TransitAddressFactory(city="Jaipur", state="Rajasthan")
        with patch(
            "apps.transit.services.photon_geocoder.requests.request"
        ) as mock_request:
            response = client.get(
                "/api/transit/v1/addresses/fuzzy-search/",
                {"q": "Jaipur", "local_only": "1"},
            )

        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [str(saved.pk)]
        mock_request.assert_not_called()


class TestPhotonNormalization:
    """Verify GeoJSON normalization drops unusable or non-Indian features."""

    def test_rejects_non_indian_feature(self):
        """Features outside India are excluded from suggestions."""
        feature = SAMPLE_PHOTON_RESPONSE["features"][0].copy()
        feature["properties"] = {
            **feature["properties"],
            "countrycode": "US",
        }
        assert normalize_photon_feature(feature) is None

    def test_rejects_missing_coordinates(self):
        """Features without valid geometry are ignored."""
        assert normalize_photon_feature({"properties": {"name": "Place"}}) is None
