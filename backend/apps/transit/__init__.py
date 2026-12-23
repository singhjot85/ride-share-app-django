"""
Transit application package exporting dynamic model getters and app settings.
"""

import typing

from core.apps.crm import get_customer_model
from django.apps import apps as django_apps
from django.conf import settings

from apps.transit.app_settings import TransitSettings

if typing.TYPE_CHECKING:
    from apps.transit.models_abstract import (
        AbstractCargoCategory,
        AbstractCargoDocument,
        AbstractIdempotencyKey,
        AbstractOrderReview,
        AbstractOrderStatusEvent,
        AbstractRouteProviderLog,
        AbstractTransitAddress,
        AbstractTransitCargo,
        AbstractTransitOrder,
        AbstractTransitRoute,
        AbstractTransitTrip,
        AbstractTripStatusEvent,
        AbstractVehicle,
    )

app_settings: TransitSettings = TransitSettings()


def get_vehicle_model() -> type["AbstractVehicle"]:
    """
    Return the configured Vehicle model resolved from ``settings.TRANSIT_VEHICLE_MODEL``.
    """
    return typing.cast(
        type["AbstractVehicle"],
        django_apps.get_model(settings.TRANSIT_VEHICLE_MODEL, require_ready=False),
    )


def get_transit_address_model() -> type["AbstractTransitAddress"]:
    """
    Return the configured TransitAddress model resolved from ``settings.TRANSIT_ADDRESS_MODEL``.
    """
    return typing.cast(
        type["AbstractTransitAddress"],
        django_apps.get_model(settings.TRANSIT_ADDRESS_MODEL, require_ready=False),
    )


def get_transit_route_model() -> type["AbstractTransitRoute"]:
    """
    Return the configured TransitRoute model resolved from ``settings.TRANSIT_ROUTE_MODEL``.
    """
    return typing.cast(
        type["AbstractTransitRoute"],
        django_apps.get_model(settings.TRANSIT_ROUTE_MODEL, require_ready=False),
    )


def get_route_provider_log_model() -> type["AbstractRouteProviderLog"]:
    """
    Return the configured RouteProviderLog model resolved from ``settings.TRANSIT_ROUTE_PROVIDER_LOG_MODEL``.
    """
    return typing.cast(
        type["AbstractRouteProviderLog"],
        django_apps.get_model(
            settings.TRANSIT_ROUTE_PROVIDER_LOG_MODEL, require_ready=False
        ),
    )


def get_cargo_category_model() -> type["AbstractCargoCategory"]:
    """
    Return the configured CargoCategory model resolved from ``settings.TRANSIT_CARGO_CATEGORY_MODEL``.
    """
    return typing.cast(
        type["AbstractCargoCategory"],
        django_apps.get_model(
            settings.TRANSIT_CARGO_CATEGORY_MODEL, require_ready=False
        ),
    )


def get_transit_trip_model() -> type["AbstractTransitTrip"]:
    """
    Return the configured TransitTrip model resolved from ``settings.TRANSIT_TRIP_MODEL``.
    """
    return typing.cast(
        type["AbstractTransitTrip"],
        django_apps.get_model(settings.TRANSIT_TRIP_MODEL, require_ready=False),
    )


def get_transit_order_model() -> type["AbstractTransitOrder"]:
    """
    Return the configured TransitOrder model resolved from ``settings.TRANSIT_ORDER_MODEL``.
    """
    return typing.cast(
        type["AbstractTransitOrder"],
        django_apps.get_model(settings.TRANSIT_ORDER_MODEL, require_ready=False),
    )


def get_transit_cargo_model() -> type["AbstractTransitCargo"]:
    """
    Return the configured TransitCargo model resolved from ``settings.TRANSIT_CARGO_MODEL``.
    """
    return typing.cast(
        type["AbstractTransitCargo"],
        django_apps.get_model(settings.TRANSIT_CARGO_MODEL, require_ready=False),
    )


def get_cargo_document_model() -> type["AbstractCargoDocument"]:
    """
    Return the configured CargoDocument model resolved from ``settings.TRANSIT_CARGO_DOCUMENT_MODEL``.
    """
    return typing.cast(
        type["AbstractCargoDocument"],
        django_apps.get_model(
            settings.TRANSIT_CARGO_DOCUMENT_MODEL, require_ready=False
        ),
    )


def get_order_status_event_model() -> type["AbstractOrderStatusEvent"]:
    """
    Return the configured OrderStatusEvent model resolved from ``settings.TRANSIT_ORDER_STATUS_EVENT_MODEL``.
    """
    return typing.cast(
        type["AbstractOrderStatusEvent"],
        django_apps.get_model(
            settings.TRANSIT_ORDER_STATUS_EVENT_MODEL, require_ready=False
        ),
    )


def get_trip_status_event_model() -> type["AbstractTripStatusEvent"]:
    """
    Return the configured TripStatusEvent model resolved from ``settings.TRANSIT_TRIP_STATUS_EVENT_MODEL``.
    """
    return typing.cast(
        type["AbstractTripStatusEvent"],
        django_apps.get_model(
            settings.TRANSIT_TRIP_STATUS_EVENT_MODEL, require_ready=False
        ),
    )


def get_order_review_model() -> type["AbstractOrderReview"]:
    """
    Return the configured OrderReview model resolved from ``settings.TRANSIT_ORDER_REVIEW_MODEL``.
    """
    return typing.cast(
        type["AbstractOrderReview"],
        django_apps.get_model(settings.TRANSIT_ORDER_REVIEW_MODEL, require_ready=False),
    )


def get_idempotency_key_model() -> type["AbstractIdempotencyKey"]:
    """
    Return the configured IdempotencyKey model resolved from ``settings.TRANSIT_IDEMPOTENCY_KEY_MODEL``.
    """
    return typing.cast(
        type["AbstractIdempotencyKey"],
        django_apps.get_model(
            settings.TRANSIT_IDEMPOTENCY_KEY_MODEL, require_ready=False
        ),
    )


__all__ = [
    "app_settings",
    "get_cargo_category_model",
    "get_cargo_document_model",
    "get_customer_model",
    "get_idempotency_key_model",
    "get_order_review_model",
    "get_order_status_event_model",
    "get_route_provider_log_model",
    "get_transit_address_model",
    "get_transit_cargo_model",
    "get_transit_order_model",
    "get_transit_route_model",
    "get_transit_trip_model",
    "get_trip_status_event_model",
    "get_vehicle_model",
]
