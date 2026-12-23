"""
Base model registry and app override mappings for the host application.
"""

from core.config.settings.base_models import *

# Host Application Model Settings
USERS_APP = "apps.users"
AUTH_USER_MODEL = "users.User"

TRANSIT_APP = "apps.transit"
TRANSIT_VEHICLE_MODEL = "transit.Vehicle"
TRANSIT_ADDRESS_MODEL = "transit.TransitAddress"
TRANSIT_ROUTE_MODEL = "transit.TransitRoute"
TRANSIT_ROUTE_PROVIDER_LOG_MODEL = "transit.RouteProviderLog"
TRANSIT_CARGO_CATEGORY_MODEL = "transit.CargoCategory"
TRANSIT_TRIP_MODEL = "transit.TransitTrip"
TRANSIT_ORDER_MODEL = "transit.TransitOrder"
TRANSIT_CARGO_MODEL = "transit.TransitCargo"
TRANSIT_CARGO_DOCUMENT_MODEL = "transit.CargoDocument"
TRANSIT_ORDER_STATUS_EVENT_MODEL = "transit.OrderStatusEvent"
TRANSIT_TRIP_STATUS_EVENT_MODEL = "transit.TripStatusEvent"
TRANSIT_ORDER_REVIEW_MODEL = "transit.OrderReview"
TRANSIT_IDEMPOTENCY_KEY_MODEL = "transit.IdempotencyKey"

PROJECT_APPS = [*PROJECT_APPS, TRANSIT_APP]
DJANGO_TENANT_PRIVATE_APPS = [*DJANGO_TENANT_PRIVATE_APPS, TRANSIT_APP]

# Global application override mapping
APP_OVERRIDE_MAP: dict[str, str] = {
    **globals().get("APP_OVERRIDE_MAP", {}),
    "users": USERS_APP,
}
