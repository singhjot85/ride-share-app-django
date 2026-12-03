"""
Application configuration for the Transit app.
"""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TransitConfig(AppConfig):
    """
    AppConfig for route-based logistics trips, parcel bookings, and cargo metadata.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.transit"
    label = "transit"
    verbose_name = _("Transit & Parcel Logistics")

    def ready(self) -> None:
        """
        Import transit fixture seeders so they register with seeder registries.
        """
        import apps.transit.fixtures.seeder  # noqa: F401, PLC0415
