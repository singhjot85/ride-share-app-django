"""
PostgreSQL concurrency tests verifying deadlock-free locking and capacity invariants.
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from core.apps.security import get_security_key_model
from core.apps.security.constants import KeyStatus
from core.apps.security.factories import SecurityKeyFactory
from django.db import connection, connections
from django_tenants.utils import schema_context

from apps.transit import get_transit_order_model, get_transit_trip_model
from apps.transit.constants import OrderStatus, TripStatus
from apps.transit.factories import (
    TransitOrderFactory,
    TransitTripFactory,
    VehicleFactory,
)
from apps.transit.services import OrderService, TripService

TransitOrder = get_transit_order_model()
TransitTrip = get_transit_trip_model()


def _ensure_active_security_key() -> None:
    """Create an active primary SecurityKey in the current schema if absent."""
    SecurityKey = get_security_key_model()
    if not SecurityKey.objects.filter(
        status=KeyStatus.ACTIVE, is_primary=True
    ).exists():
        SecurityKeyFactory()


class TestTransitConcurrency:
    """
    Exercise real PostgreSQL row locks across concurrent worker threads.
    """

    def test_concurrent_accepts_respect_remaining_capacity(self, django_db_blocker):
        """Two concurrent OrderService.accept calls for 60kg on a 100kg trip allow only one."""
        with django_db_blocker.unblock():
            with schema_context("test_schema"):
                _ensure_active_security_key()
                vehicle = VehicleFactory(
                    registration_number=f"CONC{uuid.uuid4().hex[:8].upper()}"
                )
                trip = TransitTripFactory(
                    driver=vehicle.owner,
                    vehicle=vehicle,
                    total_weight_kg=Decimal("100.00"),
                    remaining_weight_kg=Decimal("100.00"),
                )
                ord1 = TransitOrderFactory(
                    trip=trip,
                    total_weight_kg=Decimal("60.00"),
                    status=OrderStatus.REQUESTED,
                )
                ord2 = TransitOrderFactory(
                    trip=trip,
                    total_weight_kg=Decimal("60.00"),
                    status=OrderStatus.REQUESTED,
                )
                schema_name = connection.schema_name

                def _accept(order_id):
                    try:
                        with schema_context(schema_name):
                            return OrderService.accept(order_id, driver=trip.driver)
                    finally:
                        connections.close_all()

                try:
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        f1 = pool.submit(_accept, ord1.pk)
                        f2 = pool.submit(_accept, ord2.pk)
                        r1, r2 = f1.result(), f2.result()

                    successes = [r for r in (r1, r2) if r.success]
                    failures = [r for r in (r1, r2) if not r.success]
                    assert len(successes) == 1
                    assert len(failures) == 1

                    trip.refresh_from_db()
                    assert trip.remaining_weight_kg == Decimal("40.00")
                finally:
                    for obj in TransitOrder.objects.filter(pk__in=[ord1.pk, ord2.pk]):
                        obj.delete(soft=False)
                    trip.delete(soft=False)
                    vehicle.delete(soft=False)

    def test_concurrent_depart_vs_accept_never_deadlocks_or_corrupts(
        self, django_db_blocker
    ):
        """Concurrent TripService.depart and OrderService.accept maintain consistent invariants."""
        with django_db_blocker.unblock():
            with schema_context("test_schema"):
                _ensure_active_security_key()
                vehicle = VehicleFactory(
                    registration_number=f"CONC{uuid.uuid4().hex[:8].upper()}"
                )
                trip = TransitTripFactory(
                    driver=vehicle.owner,
                    vehicle=vehicle,
                    total_weight_kg=Decimal("100.00"),
                    remaining_weight_kg=Decimal("100.00"),
                )
                order = TransitOrderFactory(
                    trip=trip,
                    total_weight_kg=Decimal("40.00"),
                    status=OrderStatus.REQUESTED,
                )
                schema_name = connection.schema_name

                def _depart():
                    try:
                        with schema_context(schema_name):
                            return TripService.depart(trip.pk, driver=trip.driver)
                    finally:
                        connections.close_all()

                def _accept():
                    try:
                        with schema_context(schema_name):
                            return OrderService.accept(order.pk, driver=trip.driver)
                    finally:
                        connections.close_all()

                try:
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        f_dep = pool.submit(_depart)
                        f_acc = pool.submit(_accept)
                        dep_res, acc_res = f_dep.result(), f_acc.result()

                    assert dep_res.success is True
                    trip.refresh_from_db()
                    order.refresh_from_db()
                    assert trip.status == TripStatus.IN_TRANSIT
                    assert trip.remaining_weight_kg == Decimal("100.00")
                    assert order.status in (OrderStatus.BOUNCED, OrderStatus.CANCELLED)
                    assert isinstance(acc_res.success, bool)
                finally:
                    order.delete(soft=False)
                    trip.delete(soft=False)
                    vehicle.delete(soft=False)
