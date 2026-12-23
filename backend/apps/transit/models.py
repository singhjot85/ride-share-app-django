"""
Concrete swappable models for the Transit application.
"""

from apps.transit import models_abstract


class TransitAddress(models_abstract.AbstractTransitAddress):
    """
    Concrete swappable TransitAddress model.
    """

    class Meta(models_abstract.AbstractTransitAddress.Meta):
        swappable = "TRANSIT_ADDRESS_MODEL"


class TransitRoute(models_abstract.AbstractTransitRoute):
    """
    Concrete swappable TransitRoute model.
    """

    class Meta(models_abstract.AbstractTransitRoute.Meta):
        swappable = "TRANSIT_ROUTE_MODEL"


class RouteProviderLog(models_abstract.AbstractRouteProviderLog):
    """
    Concrete swappable RouteProviderLog model.
    """

    class Meta(models_abstract.AbstractRouteProviderLog.Meta):
        swappable = "TRANSIT_ROUTE_PROVIDER_LOG_MODEL"


class CargoCategory(models_abstract.AbstractCargoCategory):
    """
    Concrete swappable CargoCategory model.
    """

    class Meta(models_abstract.AbstractCargoCategory.Meta):
        swappable = "TRANSIT_CARGO_CATEGORY_MODEL"


class Vehicle(models_abstract.AbstractVehicle):
    """
    Concrete swappable Vehicle stub model.
    """

    class Meta(models_abstract.AbstractVehicle.Meta):
        swappable = "TRANSIT_VEHICLE_MODEL"


class TransitTrip(models_abstract.AbstractTransitTrip):
    """
    Concrete swappable TransitTrip model.
    """

    class Meta(models_abstract.AbstractTransitTrip.Meta):
        swappable = "TRANSIT_TRIP_MODEL"


class TransitOrder(models_abstract.AbstractTransitOrder):
    """
    Concrete swappable TransitOrder model.
    """

    class Meta(models_abstract.AbstractTransitOrder.Meta):
        swappable = "TRANSIT_ORDER_MODEL"


class TransitCargo(models_abstract.AbstractTransitCargo):
    """
    Concrete swappable TransitCargo model.
    """

    class Meta(models_abstract.AbstractTransitCargo.Meta):
        swappable = "TRANSIT_CARGO_MODEL"


class CargoDocument(models_abstract.AbstractCargoDocument):
    """
    Concrete swappable CargoDocument model.
    """

    class Meta(models_abstract.AbstractCargoDocument.Meta):
        swappable = "TRANSIT_CARGO_DOCUMENT_MODEL"


class OrderStatusEvent(models_abstract.AbstractOrderStatusEvent):
    """
    Concrete swappable OrderStatusEvent model.
    """

    class Meta(models_abstract.AbstractOrderStatusEvent.Meta):
        swappable = "TRANSIT_ORDER_STATUS_EVENT_MODEL"


class TripStatusEvent(models_abstract.AbstractTripStatusEvent):
    """
    Concrete swappable TripStatusEvent model.
    """

    class Meta(models_abstract.AbstractTripStatusEvent.Meta):
        swappable = "TRANSIT_TRIP_STATUS_EVENT_MODEL"


class OrderReview(models_abstract.AbstractOrderReview):
    """
    Concrete swappable OrderReview model.
    """

    class Meta(models_abstract.AbstractOrderReview.Meta):
        swappable = "TRANSIT_ORDER_REVIEW_MODEL"


class IdempotencyKey(models_abstract.AbstractIdempotencyKey):
    """
    Concrete swappable IdempotencyKey model.
    """

    class Meta(models_abstract.AbstractIdempotencyKey.Meta):
        swappable = "TRANSIT_IDEMPOTENCY_KEY_MODEL"


__all__ = [
    "CargoCategory",
    "CargoDocument",
    "IdempotencyKey",
    "OrderReview",
    "OrderStatusEvent",
    "RouteProviderLog",
    "TransitAddress",
    "TransitCargo",
    "TransitOrder",
    "TransitRoute",
    "TransitTrip",
    "TripStatusEvent",
    "Vehicle",
]
