"""
App-level configuration descriptors for the Transit application.
"""

from core.utils.app_settings import BaseSettings
from core.utils.app_settings.types import Settings


class TransitSettings(BaseSettings):
    """
    Runtime settings container for transit domain rules and constraints.
    """

    SETTINGS_KEY = "TRANSIT_SETTINGS"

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
