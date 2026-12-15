"""
DRF ViewSets dispatching Transit Trip and Order lifecycle commands.

Every mutating action requires an ``Idempotency-Key`` HTTP header, resolves
the authenticated customer via ``Customer.objects.get_or_create_for_user``,
and delegates transactional state transitions to ``TripService`` or ``OrderService``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.contrib.gis.geos import LineString, Point
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.transit import (
    get_customer_model,
    get_transit_address_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_vehicle_model,
)
from apps.transit.api.serializers import (
    OrderCreateSerializer,
    OrderOTPSerializer,
    OrderReasonSerializer,
    TransitAddressCreateSerializer,
    TransitAddressSerializer,
    TripActionSerializer,
    TripCreateSerializer,
    VehicleCreateSerializer,
    VehicleSerializer,
)
from apps.transit.constants import (
    DefaultOrderReasons,
    DefaultTripReasons,
    OrderEventRole,
)
from apps.transit.services import OrderService, TripService
from apps.users.permissions import IsAuthenticatedDriver, IsAuthenticatedShipper

if TYPE_CHECKING:
    from apps.transit.fsm.types import TransitionResult


class _BaseTransitViewSet(viewsets.GenericViewSet):
    """
    Shared ViewSet helpers for ``Idempotency-Key`` enforcement and response formatting.
    """

    @staticmethod
    def _require_idempotency_key(request) -> tuple[str | None, Response | None]:
        key = (request.headers.get("Idempotency-Key") or "").strip()
        if not key:
            return None, Response(
                {"detail": "Idempotency-Key header is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return key, None

    @staticmethod
    def _get_customer(request) -> Any:
        customer_model = get_customer_model()
        return get_object_or_404(customer_model.available_objects, user=request.user)

    @staticmethod
    def _result_response(
        result: TransitionResult, *, created_status: int | None = None
    ) -> Response:
        http_code = (
            created_status
            if (created_status and result.success and not result.replayed)
            else result.http_status
        )
        return Response(
            {
                "success": result.success,
                "status": result.status,
                "reason_code": result.reason_code,
                "replayed": result.replayed,
                "event_id": result.event_id,
                "data": result.data,
            },
            status=http_code,
        )


class TransitTripViewSet(_BaseTransitViewSet):
    """
    Driver endpoints for creating and transitioning TransitTrips.
    """

    permission_classes = [IsAuthenticatedDriver]
    queryset = get_transit_trip_model().available_objects.none()

    def create(self, request):
        """Publish a new open TransitTrip via ``TripService.create``."""
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        serializer = TripCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        address_model = get_transit_address_model()
        vehicle = get_object_or_404(
            get_vehicle_model().available_objects, pk=data["vehicle_id"]
        )
        origin = get_object_or_404(
            address_model.available_objects, pk=data["origin_id"]
        )
        destination = get_object_or_404(
            address_model.available_objects, pk=data["destination_id"]
        )
        driver = self._get_customer(request)

        # TODO(analytics-service): Replace straight-line LineString with route geometry
        # fetched from an analytics/routing service.
        path = LineString(origin.point.coords, destination.point.coords, srid=4326)
        result = TripService.create(
            driver=driver,
            vehicle=vehicle,
            origin=origin,
            destination=destination,
            departure_at=data["departure_at"],
            eta=data["eta"],
            total_weight_kg=data["total_weight_kg"],
            price_per_kg=data["price_per_kg"],
            path=path,
            max_detour_km=data["max_detour_km"],
            allows_hazardous=data["allows_hazardous"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result, created_status=status.HTTP_201_CREATED)

    def _run_trip_action(self, request, pk, service_fn, *, default_reason: str = ""):
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        reason = (request.data.get("reason") or "").strip() or default_reason
        serializer = TripActionSerializer(data={"reason": reason})
        serializer.is_valid(raise_exception=True)

        driver = self._get_customer(request)
        result = service_fn(
            pk,
            driver=driver,
            reason=serializer.validated_data["reason"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result)

    @action(detail=True, methods=["post"])
    def depart(self, request, pk=None):
        """Transition a trip from ``open`` to ``in_transit``."""
        return self._run_trip_action(
            request, pk, TripService.depart, default_reason=DefaultTripReasons.DEPARTED
        )

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """Transition a trip from ``in_transit`` to ``completed``."""
        return self._run_trip_action(
            request,
            pk,
            TripService.complete,
            default_reason=DefaultTripReasons.COMPLETED,
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel an ``open`` or ``in_transit`` trip."""
        return self._run_trip_action(
            request, pk, TripService.cancel, default_reason=DefaultTripReasons.CANCELLED
        )


class TransitOrderViewSet(_BaseTransitViewSet):
    """
    Shipper and driver endpoints for creating and transitioning TransitOrders.
    """

    queryset = get_transit_order_model().available_objects.none()

    def get_permissions(self):
        """Assign shipper, driver, or dual-role permissions per action."""
        if self.action == "create":
            return [IsAuthenticatedShipper()]
        if self.action == "cancel":
            return [
                IsAuthenticated(),
                (IsAuthenticatedShipper | IsAuthenticatedDriver)(),
            ]
        return [IsAuthenticatedDriver()]

    def create(self, request):
        """Create a new TransitOrder booking via ``OrderService.create``."""
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        address_model = get_transit_address_model()
        pickup = get_object_or_404(
            address_model.available_objects, pk=data["pickup_id"]
        )
        drop = get_object_or_404(address_model.available_objects, pk=data["drop_id"])
        shipper = self._get_customer(request)

        recipient = None
        if data.get("recipient_id"):
            recipient = get_object_or_404(
                get_customer_model().available_objects,
                pk=data["recipient_id"],
            )

        result = OrderService.create(
            trip_id=data["trip_id"],
            shipper=shipper,
            pickup=pickup,
            drop=drop,
            total_weight_kg=data["total_weight_kg"],
            price=data["price"],
            recipient_name=data["recipient_name"],
            recipient_phone=data["recipient_phone"],
            recipient=recipient,
            payment_timing=data.get("payment_timing"),
            idempotency_key=idemp_key,
        )
        return self._result_response(result, created_status=status.HTTP_201_CREATED)

    def _run_driver_reason_action(
        self, request, pk, service_fn, *, default_reason: str = ""
    ):
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        actor_type = (
            OrderEventRole.DRIVER
            if getattr(request.user, "is_driver", False)
            else OrderEventRole.SHIPPER
        )
        reason = (request.data.get("reason") or "").strip() or default_reason
        serializer = OrderReasonSerializer(
            data={"actor_type": actor_type, "reason": reason}
        )
        serializer.is_valid(raise_exception=True)

        driver = self._get_customer(request)
        result = service_fn(
            pk,
            driver=driver,
            reason=serializer.validated_data["reason"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        """Driver accepts a requested order."""
        return self._run_driver_reason_action(
            request,
            pk,
            OrderService.accept,
            default_reason=DefaultOrderReasons.ACCEPTED,
        )

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Driver rejects a requested order."""
        return self._run_driver_reason_action(
            request,
            pk,
            OrderService.reject,
            default_reason=DefaultOrderReasons.REJECTED,
        )

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Shipper or driver cancels an order."""
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        payload = {
            "reason": (request.data.get("reason") or "").strip()
            or DefaultOrderReasons.CANCELLED,
        }
        if "actor_type" in request.data:
            payload["actor_type"] = request.data["actor_type"]

        serializer = OrderReasonSerializer(data=payload)
        serializer.is_valid(raise_exception=True)

        actor = self._get_customer(request)
        actor_type = serializer.validated_data.get("actor_type")
        if not actor_type:
            order = (
                get_transit_order_model()
                .available_objects.select_related("trip")
                .filter(pk=pk)
                .first()
            )
            if order and order.trip.driver_id == actor.pk:
                actor_type = OrderEventRole.DRIVER
            else:
                actor_type = OrderEventRole.SHIPPER

        result = OrderService.cancel(
            pk,
            actor=actor,
            actor_type=actor_type,
            reason=serializer.validated_data["reason"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result)

    @action(detail=True, methods=["post"])
    def pickup(self, request, pk=None):
        """Driver confirms cargo pickup with pickup OTP."""
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        serializer = OrderOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        driver = self._get_customer(request)
        result = OrderService.pickup(
            pk,
            driver=driver,
            otp_code=data["otp_code"],
            payment_settled=data["payment_settled"],
            reason=data["reason"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result)

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        """Driver confirms cargo delivery with recipient delivery OTP."""
        idemp_key, err = self._require_idempotency_key(request)
        if err is not None:
            return err

        serializer = OrderOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        driver = self._get_customer(request)
        result = OrderService.deliver(
            pk,
            driver=driver,
            otp_code=data["otp_code"],
            reason=data["reason"],
            idempotency_key=idemp_key,
        )
        return self._result_response(result)


class TransitVehicleViewSet(
    _BaseTransitViewSet, mixins.RetrieveModelMixin, mixins.ListModelMixin
):
    """
    Driver endpoints for registering, retrieving, and listing Vehicles.
    """

    permission_classes = [IsAuthenticatedDriver]
    serializer_class = VehicleSerializer
    queryset = get_vehicle_model().available_objects.none()

    def get_queryset(self):
        """Scope vehicles to the authenticated driver's customer unless staff."""
        qs = get_vehicle_model().available_objects.select_related("owner")
        if getattr(self.request.user, "is_staff", False):
            return qs
        return qs.filter(owner=self._get_customer(self.request))

    def list(self, request, *args, **kwargs):
        """List vehicles for the caller (or a specific ``?customer=<uuid>``)."""
        queryset = self.filter_queryset(self.get_queryset())
        customer_id = request.query_params.get("customer")
        if customer_id:
            if not getattr(request.user, "is_staff", False) and str(customer_id) != str(
                self._get_customer(request).pk
            ):
                return Response(
                    {"detail": "Cannot list vehicles for another customer."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            queryset = queryset.filter(owner_id=customer_id)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def create(self, request):
        """Create a Vehicle owned by the authenticated driver customer."""
        serializer = VehicleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        owner = self._get_customer(request)
        vehicle = get_vehicle_model().available_objects.create(
            owner=owner,
            registration_number=data["registration_number"],
            make_model=data["make_model"],
            capacity_weight_kg=data["capacity_weight_kg"],
        )
        return Response(
            {
                "id": str(vehicle.pk),
                "registration_number": vehicle.registration_number,
                "make_model": vehicle.make_model,
                "capacity_weight_kg": str(vehicle.capacity_weight_kg),
            },
            status=status.HTTP_201_CREATED,
        )


class TransitAddressViewSet(_BaseTransitViewSet, mixins.RetrieveModelMixin):
    """
    Authenticated endpoints for retrieving, creating, and searching TransitAddress records.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = TransitAddressSerializer
    queryset = get_transit_address_model().available_objects.none()

    def get_queryset(self):
        """Return available TransitAddress records."""
        return get_transit_address_model().available_objects.all()

    def create(self, request):
        """Create a TransitAddress with WGS84 Point geometry."""
        serializer = TransitAddressCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        address = get_transit_address_model().available_objects.create(
            address_line_1=data["address_line_1"],
            address_line_2=data["address_line_2"],
            city=data["city"],
            state=data["state"],
            postal_code=data["postal_code"],
            country=data["country"],
            point=Point(data["longitude"], data["latitude"], srid=4326),
            geocoder_place_id=data["geocoder_place_id"],
        )
        return Response(
            TransitAddressSerializer(address).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], url_path="fuzzy-search")
    def fuzzy_search(self, request):
        """Fuzzy-search TransitAddress records (deferred to core fuzzy search adapter)."""
        # TODO: Implement using core's generic fuzzy search adapter once available.
        return Response(
            {"detail": "Fuzzy search adapter not yet implemented."},
            status=status.HTTP_501_NOT_IMPLEMENTED,
        )
