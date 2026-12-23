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
        Import fixture seeders and register transit service log models.
        """
        from core.services.registry import service_log_registry  # noqa: PLC0415

        import apps.transit.fixtures.seeder  # noqa: F401, PLC0415
        from apps.transit import get_route_provider_log_model  # noqa: PLC0415

        service_log_registry.register(
            get_route_provider_log_model(),
            key="transit.route_provider_log",
        )
