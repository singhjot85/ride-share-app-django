"""
Setup seeder exports and development seeders for the Transit application.
"""

from __future__ import annotations

from core.libraries.seeder import BaseSeeder, FileBasedLoader, GetorCreateObject
from django.conf import settings

from apps.transit import get_transit_address_model, get_vehicle_model
from apps.transit.fixtures.seeder import CargoCategoryFixtureSeeder
from setup.crm.seeder import DevCustomerSeeder

TransitAddress = get_transit_address_model()
Vehicle = get_vehicle_model()


class DevTransitAddressSeeder(BaseSeeder):
    """Development mock seeder for TransitAddress highway/hub locations."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    loader = FileBasedLoader(
        directory_name="setup/transit/dev_transit_addresses/addresses.json",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=TransitAddress,
        lookup_fields=("geocoder_place_id",),
        default_fields=(
            "address_line_1",
            "address_line_2",
            "city",
            "state",
            "postal_code",
            "country",
            "point",
        ),
    )


class DevVehicleSeeder(BaseSeeder):
    """Development mock seeder for driver Vehicles."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    depends_on = [DevCustomerSeeder]
    loader = FileBasedLoader(
        directory_name="setup/transit/dev_vehicles/vehicles.json",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=Vehicle,
        lookup_fields=("registration_number",),
        default_fields=(
            "owner",
            "registration_number",
            "make_model",
            "capacity_weight_kg",
            "is_active",
        ),
    )


__all__ = [
    "CargoCategoryFixtureSeeder",
    "DevTransitAddressSeeder",
    "DevVehicleSeeder",
]
