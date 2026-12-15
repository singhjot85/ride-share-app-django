"""
Unit and integration tests for the host Users app, swapped model, and role permissions.
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIRequestFactory

from apps.users import get_user_model
from apps.users.factories import UserFactory
from apps.users.permissions import (
    IsAuthenticatedDriver,
    IsAuthenticatedShipper,
)

User = get_user_model()


@pytest.fixture
def api_factory():
    """Return DRF APIRequestFactory for permission tests."""
    return APIRequestFactory()


@pytest.fixture
def regular_user(db):
    """Create an active user with neither driver nor shipper role."""
    return UserFactory(
        username="regular_user",
        email="regular@example.com",
        phone_number="+919876543220",
        is_active=True,
    )


@pytest.fixture
def driver_user(db):
    """Create an active user with is_driver=True."""
    return UserFactory(
        username="driver_user",
        email="driver@example.com",
        phone_number="+919876543221",
        is_active=True,
        is_driver=True,
    )


@pytest.fixture
def shipper_user(db):
    """Create an active user with is_shipper=True."""
    return UserFactory(
        username="shipper_user",
        email="shipper@example.com",
        phone_number="+919876543222",
        is_active=True,
        is_shipper=True,
    )


@pytest.fixture
def dual_role_user(db):
    """Create an active user with both is_driver=True and is_shipper=True."""
    return UserFactory(
        username="dual_user",
        email="dual@example.com",
        phone_number="+919876543223",
        is_active=True,
        is_driver=True,
        is_shipper=True,
    )


@pytest.fixture
def inactive_driver_user(db):
    """Create an inactive user with is_driver=True."""
    return UserFactory(
        username="inactive_driver",
        email="inactive_driver@example.com",
        phone_number="+919876543224",
        is_active=False,
        is_driver=True,
    )


@pytest.fixture
def inactive_shipper_user(db):
    """Create an inactive user with is_shipper=True."""
    return UserFactory(
        username="inactive_shipper",
        email="inactive_shipper@example.com",
        phone_number="+919876543225",
        is_active=False,
        is_shipper=True,
    )


class TestUserModel:
    """Tests for the swapped host User model."""

    def test_user_model_is_host_model(self):
        """Assert dynamic getter resolves the host User model."""
        assert User.__module__ == "apps.users.models"

    def test_user_flags_default_to_false(self, regular_user):
        """Assert is_driver and is_shipper default to False."""
        assert regular_user.is_driver is False
        assert regular_user.is_shipper is False

    def test_create_driver_user(self, driver_user):
        """Assert user can be created with is_driver=True."""
        assert driver_user.is_driver is True
        assert driver_user.is_shipper is False

    def test_create_shipper_user(self, shipper_user):
        """Assert user can be created with is_shipper=True."""
        assert shipper_user.is_driver is False
        assert shipper_user.is_shipper is True

    def test_create_dual_role_user(self, dual_role_user):
        """Assert user can have both driver and shipper flags set to True."""
        assert dual_role_user.is_driver is True
        assert dual_role_user.is_shipper is True


class TestIsAuthenticatedDriverPermission:
    """Tests for the IsAuthenticatedDriver permission class."""

    def test_anonymous_user_denied(self, api_factory):
        """Assert unauthenticated user is denied."""
        request = api_factory.get("/")
        request.user = AnonymousUser()
        permission = IsAuthenticatedDriver()
        assert permission.has_permission(request, None) is False

    def test_regular_user_denied(self, api_factory, regular_user):
        """Assert authenticated user without is_driver is denied."""
        request = api_factory.get("/")
        request.user = regular_user
        permission = IsAuthenticatedDriver()
        assert permission.has_permission(request, None) is False

    def test_driver_user_allowed(self, api_factory, driver_user):
        """Assert authenticated active driver is granted access."""
        request = api_factory.get("/")
        request.user = driver_user
        permission = IsAuthenticatedDriver()
        assert permission.has_permission(request, None) is True

    def test_dual_role_user_allowed(self, api_factory, dual_role_user):
        """Assert user with both roles is granted driver access."""
        request = api_factory.get("/")
        request.user = dual_role_user
        permission = IsAuthenticatedDriver()
        assert permission.has_permission(request, None) is True

    def test_inactive_driver_denied(self, api_factory, inactive_driver_user):
        """Assert inactive driver user is denied."""
        request = api_factory.get("/")
        request.user = inactive_driver_user
        permission = IsAuthenticatedDriver()
        assert permission.has_permission(request, None) is False


class TestIsAuthenticatedShipperPermission:
    """Tests for the IsAuthenticatedShipper permission class."""

    def test_anonymous_user_denied(self, api_factory):
        """Assert unauthenticated user is denied."""
        request = api_factory.get("/")
        request.user = AnonymousUser()
        permission = IsAuthenticatedShipper()
        assert permission.has_permission(request, None) is False

    def test_regular_user_denied(self, api_factory, regular_user):
        """Assert authenticated user without is_shipper is denied."""
        request = api_factory.get("/")
        request.user = regular_user
        permission = IsAuthenticatedShipper()
        assert permission.has_permission(request, None) is False

    def test_shipper_user_allowed(self, api_factory, shipper_user):
        """Assert authenticated active shipper is granted access."""
        request = api_factory.get("/")
        request.user = shipper_user
        permission = IsAuthenticatedShipper()
        assert permission.has_permission(request, None) is True

    def test_dual_role_user_allowed(self, api_factory, dual_role_user):
        """Assert user with both roles is granted shipper access."""
        request = api_factory.get("/")
        request.user = dual_role_user
        permission = IsAuthenticatedShipper()
        assert permission.has_permission(request, None) is True

    def test_inactive_shipper_denied(self, api_factory, inactive_shipper_user):
        """Assert inactive shipper user is denied."""
        request = api_factory.get("/")
        request.user = inactive_shipper_user
        permission = IsAuthenticatedShipper()
        assert permission.has_permission(request, None) is False
