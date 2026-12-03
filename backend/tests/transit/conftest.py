"""
Shared fixtures for Transit application tests.
"""

import pytest
from core.apps.crm.factories import CustomerFactory, CustomerPhoneFactory

from apps.transit import get_cargo_category_model
from apps.transit.factories import (
    CargoCategoryFactory,
    TransitAddressFactory,
    TransitOrderFactory,
    TransitTripFactory,
)
from apps.transit.fixtures.seeder import CargoCategoryFixtureSeeder

CargoCategory = get_cargo_category_model()


@pytest.fixture
def seeded_categories(db):
    """
    Run CargoCategoryFixtureSeeder inside the active test tenant schema.
    """
    CargoCategoryFixtureSeeder().run()
    return CargoCategory.objects.all()


@pytest.fixture
def other_category(seeded_categories):
    """
    Return the seeded 'other' category requiring description and ops review.
    """
    return CargoCategory.objects.get(code="other")


@pytest.fixture
def general_category(seeded_categories):
    """
    Return the seeded 'general-goods' category.
    """
    return CargoCategory.objects.get(code="general-goods")


@pytest.fixture
def hazardous_category(db):
    """
    Create a hazardous cargo category for trip compatibility tests.
    """
    return CargoCategoryFactory(
        code="industrial-chemicals",
        name="Industrial Chemicals",
        is_hazardous=True,
    )


@pytest.fixture
def customer_with_phone(db):
    """
    Create a customer with a verified primary phone record.
    """
    customer = CustomerFactory(first_name="Asha", last_name="Verma")
    CustomerPhoneFactory(customer=customer, phone="+919811122233", is_primary=True)
    return customer


@pytest.fixture
def published_trip(db):
    """
    Create a standard published TransitTrip rejecting hazardous cargo.
    """
    return TransitTripFactory(allows_hazardous=False)


@pytest.fixture
def requested_order(published_trip):
    """
    Create a requested TransitOrder bound to ``published_trip``.
    """
    return TransitOrderFactory(trip=published_trip)


@pytest.fixture
def sample_address(db):
    """
    Create a standalone TransitAddress not yet referenced by any trip or order.
    """
    return TransitAddressFactory()
