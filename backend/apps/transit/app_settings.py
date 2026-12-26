"""
App-level configuration descriptors for the Transit application.
"""

from core.libraries.swappable_settings import BaseSettings
from core.libraries.swappable_settings.types import Constance, Settings


class TransitSettings(BaseSettings):
    """
    Runtime settings container for transit domain rules and constraints.
    """

    SETTINGS_KEY = "TRANSIT_SETTINGS"

    ENABLE_PUBLIC_PHOTON = Constance(
        default=False,
        data_type=bool,
        help_text="Use the public Photon endpoint for booking address suggestions.",
    )
    PUBLIC_PHOTON_URL = Constance(
        default="https://photon.komoot.io",
        data_type=str,
        help_text="Public Photon base URL used when public Photon is enabled.",
    )
    MAX_OTP_ATTEMPTS = Constance(
        default=5,
        data_type=int,
        help_text="Maximum failed delivery/pickup OTP verification attempts allowed per order.",
    )
    OTP_ATTEMPT_WINDOW_SECONDS = Constance(
        default=86400,
        data_type=int,
        help_text="Redis TTL (in seconds) for order OTP failed-attempt counters.",
    )
    DEFAULT_PAYMENT_TIMING = Constance(
        default="pay_after_accept",
        data_type=str,
        help_text="Default payment collection timing for newly created TransitOrders.",
    )
    PAYMENT_EXPIRY_SECONDS = Constance(
        default=900,
        data_type=int,
        help_text="Seconds before a pay-at-request order expires if payment is not captured.",
    )
    REQUEST_EXPIRY_SECONDS = Constance(
        default=7200,
        data_type=int,
        help_text="Seconds before an unaccepted requested order expires.",
    )
    PAYMENT_DUE_SECONDS = Constance(
        default=3600,
        data_type=int,
        help_text="Seconds after acceptance before a pay-after-accept order becomes overdue.",
    )
    MAP_TILE_URL = Constance(
        default="https://tile.openstreetmap.de/{z}/{x}/{y}.png",
        data_type=str,
        help_text="XYZ raster tile URL template used by GeoDjango admin map widgets.",
    )
    EXPIRE_ROUTE_AFTER_SECONDS = Constance(
        default=2592000,
        data_type=int,
        help_text="Seconds before a cached TransitRoute expires (default 30 days).",
    )
    ROUTE_MATCH_RADIUS_M = Constance(
        default=500,
        data_type=int,
        help_text="Maximum distance in meters from a cached route path for sub-path matching.",
    )
    FULL_START_TOLERANCE = Constance(
        default=0.01,
        data_type=float,
        help_text="Fraction threshold below which a route match is treated as starting at the origin.",
    )
    FULL_END_TOLERANCE = Constance(
        default=0.99,
        data_type=float,
        help_text="Fraction threshold above which a route match is treated as ending at the destination.",
    )
    ROUTE_JOB_TTL_SECONDS = Constance(
        default=300,
        data_type=int,
        help_text="Redis TTL (in seconds) for async route-suggestion job results.",
    )
    ORS_BASE_URL = Constance(
        default="https://api.heigit.org/openrouteservice",
        data_type=str,
        help_text="Base URL for the OpenRouteService directions API.",
    )
    ORS_PROFILE = Constance(
        default="driving-hgv",
        data_type=str,
        help_text="Default OpenRouteService routing profile.",
    )
    ORS_TIMEOUT_SECONDS = Constance(
        default=10,
        data_type=int,
        help_text="HTTP timeout in seconds for OpenRouteService requests.",
    )
    ROUTING_BACKEND = Settings(
        default="apps.transit.services.routing_service.backends.openrouteservice.OpenRouteServiceBackend",
        data_type=str,
        help_text="Dotted import path for the routing provider backend class.",
    )
    ROUTING_INTEGRATION_KEY = Settings(
        default="openrouteservice",
        data_type=str,
        help_text="Integration key used to resolve active routing provider credentials.",
    )
