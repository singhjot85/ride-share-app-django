"""
Production fixture seeders for the Transit application.
"""

from __future__ import annotations

import os

from core.libraries.seeder import BaseSeeder, FileBasedLoader, GetorCreateObject
from django.conf import settings

from apps.transit import get_cargo_category_model

CargoCategory = get_cargo_category_model()


class CargoCategoryFixtureSeeder(BaseSeeder):
    """
    Production fixture seeder for admin-editable CargoCategory catalogue rows.
    """

    is_fixture: bool = True
    tenant_type: str = getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")

    loader = FileBasedLoader(
        directory_name=os.path.join(
            settings.APP_DIR,
            "transit/fixtures/cargo_categories",
        ),
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=CargoCategory,
        lookup_fields=["code"],
        default_fields=[
            "name",
            "is_hazardous",
            "is_perishable",
            "requires_description",
            "requires_review",
            "is_active",
        ],
    )
