"""
Tests for Transit fixture seeder discovery, execution, and admin edit preservation.
"""

import pytest
from core.apps.configurations.management.commands.run_dev_seeders import (
    auto_discover_seeders,
)
from core.libraries.seeder.registry import fixture_registry, seeder_registry
from core.libraries.seeder.runner import SeedFixtures

from apps.transit import get_cargo_category_model
from apps.transit.fixtures.seeder import CargoCategoryFixtureSeeder

CargoCategory = get_cargo_category_model()


@pytest.mark.django_db
class TestCargoCategoryFixtureSeeder:
    """
    Validate CargoCategoryFixtureSeeder registration, discovery, and idempotency.
    """

    def test_fixture_seeder_registered_in_registries(self):
        """Assert CargoCategoryFixtureSeeder is in both fixture_registry and seeder_registry."""
        assert (
            fixture_registry.get("cargo_category_fixture_seeder")
            is CargoCategoryFixtureSeeder
        )
        assert (
            seeder_registry.get("cargo_category_fixture_seeder")
            is CargoCategoryFixtureSeeder
        )

    def test_auto_discover_includes_transit_fixture_seeder(self):
        """Verify auto_discover_seeders picks up setup.transit.seeder."""
        discovered = auto_discover_seeders()
        names = {mod.__name__ for mod in discovered}
        assert "setup.transit.seeder" in names

    def test_seed_fixtures_populates_all_categories_and_preserves_admin_edits(self):
        """SeedFixtures seeds 11 categories and keeps admin edits intact on subsequent runs."""
        SeedFixtures().run()
        assert CargoCategory.objects.count() >= 11

        other = CargoCategory.objects.get(code="other")
        assert other.requires_description is True
        assert other.requires_review is True

        # Simulate an admin editing a category name; GetorCreateObject must preserve it
        general = CargoCategory.objects.get(code="general-goods")
        general.name = "General Freight (Edited)"
        general.save()

        SeedFixtures().run()
        general.refresh_from_db()
        assert general.name == "General Freight (Edited)"
