"""Shared fixtures for host end-to-end API flow tests."""

import pytest
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from django_tenants.utils import schema_context
from rest_framework.test import APIClient

from apps.users.factories import UserFactory


def _make_role_client(
    client: APIClient, *, is_driver: bool = False, is_shipper: bool = False, suffix: str
):
    user = UserFactory(
        username=f"e2e_user_{suffix}",
        phone_number=f"+91980000{suffix.zfill(4)}",
        is_driver=is_driver,
        is_shipper=is_shipper,
    )
    UserCustomerAdapter().create(user)
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def driver_client(tenant_client):
    """Authenticated driver APIClient in the default test tenant."""
    return _make_role_client(tenant_client, is_driver=True, suffix="1")


@pytest.fixture
def shipper_client(db):
    """Authenticated shipper APIClient in the default test tenant."""
    client = APIClient(HTTP_HOST="test.localhost")
    return _make_role_client(client, is_shipper=True, suffix="2")


@pytest.fixture
def other_driver_client(other_tenant_client, second_tenant):
    """Authenticated driver APIClient in the isolated second tenant."""
    with schema_context(second_tenant.schema_name):
        return _make_role_client(other_tenant_client, is_driver=True, suffix="3")


@pytest.fixture
def other_shipper_client(second_tenant):
    """Authenticated shipper APIClient in the isolated second tenant."""
    client = APIClient(HTTP_HOST="other.localhost")
    with schema_context(second_tenant.schema_name):
        return _make_role_client(client, is_shipper=True, suffix="4")
