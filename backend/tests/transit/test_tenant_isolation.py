"""
Multi-tenant schema isolation tests for the Transit application.
"""

import pytest
from django_tenants.utils import schema_context

from apps.transit import get_transit_order_model, get_transit_trip_model
from apps.transit.factories import TransitOrderFactory, TransitTripFactory

TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()


@pytest.mark.django_db
class TestTransitTenantIsolation:
    """Verify tenant-scoped transit records are isolated across tenant schemas."""

    def test_trip_and_order_invisible_from_other_tenant_schema(self, second_tenant):
        """Records created in the default test tenant do not appear in another tenant."""
        trip = TransitTripFactory()
        order = TransitOrderFactory(trip=trip)

        assert TransitTrip.available_objects.filter(pk=trip.pk).exists()
        assert TransitOrder.available_objects.filter(pk=order.pk).exists()

        with schema_context(second_tenant.schema_name):
            assert not TransitTrip.available_objects.filter(pk=trip.pk).exists()
            assert not TransitOrder.available_objects.filter(pk=order.pk).exists()
