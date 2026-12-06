"""
Development seeders for Users app in the host project.
"""

from __future__ import annotations

from core.apps.users import get_user_model
from core.libraries.seeder import FileBasedLoader
from core.libraries.seeder.registry import seeder_registry
from core.setup.users.seeders import (
    DevUserSeeder as CoreDevUserSeeder,
    UserCreationMethod,
)

User = get_user_model()

seeder_registry.unregister("dev_user_seeder")


class DevUserSeeder(CoreDevUserSeeder):
    """Host DevUserSeeder extending default_fields with is_booker and is_driver."""

    label = "dev_user_seeder"
    loader = FileBasedLoader(
        directory_name="setup/users/dev_users/users.json",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = UserCreationMethod(
        model=User,
        lookup_fields=["username"],
        default_fields=[
            "password",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "create_superuser",
            "is_booker",
            "is_driver",
        ],
    )


__all__ = ["DevUserSeeder"]
