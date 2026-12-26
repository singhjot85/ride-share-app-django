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
        Import fixture seeders, register log models, integration choices, and health probes.
        """
        from core.config.health import register_health_check  # noqa: PLC0415
        from core.services.registry import service_log_registry  # noqa: PLC0415

        import apps.transit.fixtures.seeder  # noqa: F401, PLC0415
        from apps.transit import get_route_provider_log_model  # noqa: PLC0415
        from config.health import check_address_service  # noqa: PLC0415

        service_log_registry.register(
            get_route_provider_log_model(),
            key="transit.route_provider_log",
        )
        self.contribute_to_integration_choices()
        register_health_check("address_service", check_address_service)

    def contribute_to_integration_choices(self) -> None:
        """
        Register transit routing integration keys and credential provider names.

        Contributes ``TransitIntegrationKeyChoices`` and
        ``TransitCredentialsNameChoices`` to the lazy choice registries in
        ``core.apps.integrations.constants``.
        """
        from core.apps.integrations.constants import (  # noqa: PLC0415
            CredentialsNameChoices,
            IntegrationKeyChoices,
        )

        from apps.transit.constants import (  # noqa: PLC0415
            TransitCredentialsNameChoices,
            TransitIntegrationKeyChoices,
        )

        IntegrationKeyChoices.contribute(TransitIntegrationKeyChoices)
        CredentialsNameChoices.contribute(TransitCredentialsNameChoices)
