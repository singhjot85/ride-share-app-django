"""
Multi-tenant schema isolation tests for the Transit application.
"""

import pytest
from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_model,
    schema_context,
)

from apps.transit import get_transit_order_model, get_transit_trip_model
from apps.transit.factories import TransitOrderFactory, TransitTripFactory

TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()
Tenant = get_tenant_model()


@pytest.fixture
def second_tenant_schema(db):
    """Provision an isolated secondary tenant schema for cross-tenant checks."""
    schema_name = "test_schema_isolated"
    with schema_context(get_public_schema_name()):
        tenant, _ = Tenant.objects.get_or_create(
            schema_name=schema_name,
            defaults={
                "label": "Test Schema Isolated",
                "is_active": True,
                "status": "ready",
            },
        )
        tenant.create_schema(check_if_exists=True, sync_schema=True, verbosity=0)
    return schema_name


@pytest.mark.django_db
class TestTransitTenantIsolation:
    """Verify tenant-scoped transit records are isolated across tenant schemas."""

    def test_trip_and_order_invisible_from_other_tenant_schema(
        self, second_tenant_schema
    ):
        """Records created in the default test tenant do not appear in another tenant."""
        trip = TransitTripFactory()
        order = TransitOrderFactory(trip=trip)

        assert TransitTrip.available_objects.filter(pk=trip.pk).exists()
        assert TransitOrder.available_objects.filter(pk=order.pk).exists()

        with schema_context(second_tenant_schema):
            assert not TransitTrip.available_objects.filter(pk=trip.pk).exists()
            assert not TransitOrder.available_objects.filter(pk=order.pk).exists()
