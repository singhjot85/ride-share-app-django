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

    MAX_OTP_ATTEMPTS = Settings(
        default=5,
        data_type=int,
        help_text="Maximum failed delivery/pickup OTP verification attempts allowed per order.",
    )
    OTP_ATTEMPT_WINDOW_SECONDS = Settings(
        default=86400,
        data_type=int,
        help_text="Redis TTL (in seconds) for order OTP failed-attempt counters.",
    )
    DEFAULT_PAYMENT_TIMING = Settings(
        default="pay_after_accept",
        data_type=str,
        help_text="Default payment collection timing for newly created TransitOrders.",
    )
    PAYMENT_EXPIRY_SECONDS = Settings(
        default=900,
        data_type=int,
        help_text="Seconds before a pay-at-request order expires if payment is not captured.",
    )
    REQUEST_EXPIRY_SECONDS = Settings(
        default=7200,
        data_type=int,
        help_text="Seconds before an unaccepted requested order expires.",
    )
    PAYMENT_DUE_SECONDS = Settings(
        default=3600,
        data_type=int,
        help_text="Seconds after acceptance before a pay-after-accept order becomes overdue.",
    )
    MAP_TILE_URL = Settings(
        default="https://tile.openstreetmap.de/{z}/{x}/{y}.png",
        data_type=str,
        help_text="XYZ raster tile URL template used by GeoDjango admin map widgets.",
    )
