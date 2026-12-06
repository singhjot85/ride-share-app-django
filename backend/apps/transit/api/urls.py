"""
Router-backed URL configuration for Transit API endpoints (/api/transit/v1/).
"""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.transit.api.views import (
    TransitAddressViewSet,
    TransitOrderViewSet,
    TransitTripViewSet,
    TransitVehicleViewSet,
)

app_name = "transit-api"

router = DefaultRouter()
router.register("trips", TransitTripViewSet, basename="trip")
router.register("orders", TransitOrderViewSet, basename="order")
router.register("vehicles", TransitVehicleViewSet, basename="vehicle")
router.register("addresses", TransitAddressViewSet, basename="address")

urlpatterns = [
    path("v1/", include(router.urls)),
]
