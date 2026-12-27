"""
DRF ViewSets dispatching Transit Trip and Order lifecycle commands.

Every mutating action requires an ``Idempotency-Key`` HTTP header, resolves
the authenticated customer via ``Customer.objects.get_or_create_for_user``,
and delegates transactional state transitions to ``TripService`` or ``OrderService``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from core.apps.integrations import get_integration_model
from core.apps.scheduling.utils import queue_task
from django.contrib.gis.db.models.functions import Distance
from core.apps.scheduling.utils import TaskConfig, queue_task
from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.db.models.functions import Cast
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.core.cache import cache
from django.db.models import F, Q, Value
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.transit import (
    app_settings,
    get_cargo_category_model,
    get_customer_model,
    get_transit_address_model,
    get_transit_order_model,
    get_transit_route_model,
    get_transit_trip_model,
    get_vehicle_model,
)
from apps.transit.api.serializers import (
    CargoCategorySerializer,
    DriverTripSerializer,
    OrderCreateSerializer,
    OrderOTPSerializer,
    OrderReasonSerializer,
    RouteSuggestByCoordinatesSerializer,
    RouteSuggestionSerializer,
    RouteSuggestSerializer,
    TransitAddressCreateSerializer,
    TransitAddressSerializer,
    TripActionSerializer,
    TripCreateSerializer,
    TripEndpointFeatureSerializer,
    TripRouteFeatureSerializer,
    TripSearchSerializer,
    TripSummarySerializer,
    VehicleCreateSerializer,
    VehicleSerializer,
)
from apps.transit.constants import (
    DefaultOrderReasons,
    DefaultTripReasons,
    OrderEventRole,
    TripStatus,
)
from apps.transit.database.expressions import LineLocatePoint
from apps.transit.services import OrderService, RoutingService, TripService
from apps.transit.services.photon_geocoder import (
    PHOTON_SEARCH_LIMIT,
    merge_place_suggestions,
    search_photon_places,
)
from apps.transit.services.routing_service import (
    RouteMismatchError,
    RouteNotFoundError,
)
from apps.transit.tasks import fetch_route_suggestions_task
from apps.transit.utils import build_route_job_id, route_job_cache_key
from apps.users.permissions import IsAuthenticatedDriver, IsAuthenticatedShipper


def _is_truthy_param(value: str | None) -> bool:
    """Return True when a query parameter explicitly requests a boolean option."""
    return (value or "").strip().lower() in {"1", "true", "yes"}


if TYPE_CHECKING:
    from apps.transit.fsm.types import TransitionResult

Integrations = get_integration_model()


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


class TripSearchPagination(PageNumberPagination):
    """
    Bound trip discovery while allowing callers to request a smaller page.
    """

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100


class TransitTripViewSet(_BaseTransitViewSet, mixins.ListModelMixin):
    """
    Driver endpoints for creating and transitioning TransitTrips.
    """

    permission_classes = [IsAuthenticatedDriver]
    serializer_class = TripSummarySerializer
    pagination_class = TripSearchPagination
    queryset = get_transit_trip_model().available_objects.none()
    search_radius_km = 10

    def get_permissions(self):
        """Allow shippers to read open trips while keeping driver commands private."""
        if self.action == "customer":
            return [IsAuthenticated()]
        if self.action in ("list", "route"):
            return [IsAuthenticatedShipper()]
        return [IsAuthenticatedDriver()]

    def get_queryset(self):
        """Return open trips, applying validated discovery filters for list requests."""
        trips = (
            get_transit_trip_model()
            .available_objects.filter(status=TripStatus.OPEN)
            .select_related("origin", "destination", "vehicle")
        )
        if self.action == "list":
            # TODO: Move trip discovery and proximity filtering to a dedicated
            # trip search service when that service is built.
            filters = TripSearchSerializer(data=self.request.query_params)
            filters.is_valid(raise_exception=True)
            data = filters.validated_data
            address_model = get_transit_address_model()
            origin = address_model.available_objects.filter(
                pk=data["origin_id"]
            ).first()
            destination = address_model.available_objects.filter(
                pk=data["destination_id"]
            ).first()
            if origin is None or destination is None:
                return trips.none()
            radius_m = self.search_radius_km * 1000
            geom_path = Cast("path", GeometryField(srid=4326))
            pickup_frac = LineLocatePoint(
                geom_path,
                Value(origin.point, output_field=GeometryField(srid=4326)),
            )
            drop_frac = LineLocatePoint(
                geom_path,
                Value(destination.point, output_field=GeometryField(srid=4326)),
            )
            trips = (
                trips.filter(
                    remaining_weight_kg__gte=data["weight_kg"],
                    path__isnull=False,
                )
                .filter(path__dwithin=(origin.point, D(m=radius_m)))
                .filter(path__dwithin=(destination.point, D(m=radius_m)))
                .annotate(pickup_frac=pickup_frac, drop_frac=drop_frac)
                .filter(pickup_frac__lt=F("drop_frac"))
            )
            if data["is_hazardous"]:
                trips = trips.filter(allows_hazardous=True)
            if data.get("cargo_category_id"):
                trips = trips.exclude(excluded_categories__pk=data["cargo_category_id"])
            trips = trips.order_by("departure_at", "pk")
        return trips

    @action(detail=False, methods=["get"], url_path="customer")
    def customer(self, request):
        """History for the authenticated customer, in every status (polled by clients).

        Driver: all own trips with all their orders nested.
        Shipper: only trips they booked on, with only their own orders nested.
        """
        user = request.user
        is_driver = getattr(user, "is_driver", False)
        is_shipper = getattr(user, "is_shipper", False)
        if not (is_driver or is_shipper):
            return Response(
                {"detail": "Driver or shipper role required."},
                status=status.HTTP_403_FORBIDDEN,
            )
        customer = self._get_customer(request)
        trip_model = get_transit_trip_model()
        trips = (
            trip_model.available_objects.select_related(
                "origin", "destination", "vehicle"
            )
            .prefetch_related(
                "orders__pickup",
                "orders__drop",
                "orders__shipper",
                "orders__cargo_items__category",
            )
            .order_by("departure_at", "pk")
        )
        if is_driver:
            trips = trips.filter(driver=customer)
        else:
            trips = trips.filter(orders__shipper=customer).distinct()
        page = self.paginate_queryset(trips)
        if page is not None:
            serializer = DriverTripSerializer(
                page, many=True, context={"request": request}
            )
            return self.get_paginated_response(serializer.data)
        serializer = DriverTripSerializer(
            trips, many=True, context={"request": request}
        )
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def route(self, request, pk=None):
        """Return saved WGS84 trip geometry and endpoint markers as GeoJSON."""
        trip = get_object_or_404(self.get_queryset(), pk=pk)
        if not trip.path:
            return Response(
                {"detail": "This trip has no saved route geometry."},
                status=status.HTTP_404_NOT_FOUND,
            )
        collection = TripRouteFeatureSerializer([trip], many=True).data
        collection["features"].extend(
            TripEndpointFeatureSerializer(address, context={"kind": kind}).data
            for kind, address in (
                ("origin", trip.origin),
                ("destination", trip.destination),
            )
        )
        return Response(collection)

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

        try:
            path = RoutingService().slice_route_for_trip(
                get_transit_route_model(),
                data["route_id"],
                origin.point,
                destination.point,
                radius_m=app_settings.ROUTE_MATCH_RADIUS_M,
                full_start_tolerance=app_settings.FULL_START_TOLERANCE,
                full_end_tolerance=app_settings.FULL_END_TOLERANCE,
            )
        except RouteNotFoundError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_404_NOT_FOUND,
            )
        except RouteMismatchError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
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
        """Search saved addresses and Photon place suggestions.

        ``local_only=1`` keeps the booking page's saved-address lookup from
        making a provider call; other callers receive saved addresses followed
        by up to eight backend-normalized Photon results.
        """
        query = request.query_params.get("q", "").strip()
        if len(query) < 2:
            return Response([])

        saved_addresses = list(
            self.get_queryset().filter(
                Q(address_line_1__icontains=query)
                | Q(address_line_2__icontains=query)
                | Q(city__icontains=query)
            )[:20]
        )
        saved_results = list(TransitAddressSerializer(saved_addresses, many=True).data)
        if _is_truthy_param(request.query_params.get("local_only")):
            return Response(saved_results)

        provider_results = search_photon_places(query, limit=PHOTON_SEARCH_LIMIT)
        return Response(
            merge_place_suggestions(saved_results, provider_results, limit=20)
        )


class CargoCategoryViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """List active categories for the booking form."""

    permission_classes = [IsAuthenticatedShipper]
    serializer_class = CargoCategorySerializer
    queryset = get_cargo_category_model().available_objects.filter(is_active=True)


class TransitRouteViewSet(_BaseTransitViewSet):
    """
    Driver endpoints for route suggestions (sync cache hit, async Celery miss).

    Permissions: ``IsAuthenticatedDriver``.

    API details:
    - POST ``/api/transit/v1/routes/suggest/`` (saved ``origin_id`` / ``destination_id``)
    - POST ``/api/transit/v1/routes/suggest-by-coordinates/`` (raw ``origin`` / ``destination`` lat/lng)
        - **200**: Cached route suggestions returned immediately (``status: "ready"``).
        - **202**: Cache miss queued on Celery (``status: "pending"``, ``job_id``).
        - **400**: Invalid request payload.
        - **403**: Caller is not an authenticated driver.
        - **404**: ``origin_id`` or ``destination_id`` does not exist.
        - **503**: Active ``openrouteservice`` integration credentials are missing on a cache miss.
    - GET ``/api/transit/v1/routes/suggest/{job_id}/``
        - **200**: Current job payload (``pending``, ``ready``, or ``failed``).
        - **404**: Unknown or expired ``job_id``.
    """

    permission_classes = [IsAuthenticatedDriver]
    serializer_class = RouteSuggestSerializer

    def _suggest_for_points(
        self, origin: Point, destination: Point, limit: int
    ) -> Response:
        """
        Return cached suggestions synchronously or enqueue a Celery fetch on miss.
        """
        profile = app_settings.ORS_PROFILE
        cached = RoutingService().find_cached_routes(
            get_transit_route_model(),
            origin,
            destination,
            radius_m=app_settings.ROUTE_MATCH_RADIUS_M,
            profile=profile,
            full_start_tolerance=app_settings.FULL_START_TOLERANCE,
            full_end_tolerance=app_settings.FULL_END_TOLERANCE,
            limit=limit,
        )
        if cached:
            return Response(
                {
                    "status": "ready",
                    "routes": RouteSuggestionSerializer(cached, many=True).data,
                },
                status=status.HTTP_200_OK,
            )

        is_routing_active = Integrations.objects.filter(
            integration_key=app_settings.ROUTING_INTEGRATION_KEY,
            is_active=True,
        ).exists()
        if not is_routing_active:
            return Response(
                {"detail": "Routing service is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        job_id = build_route_job_id(origin, destination, profile)
        cache_key = route_job_cache_key(job_id)
        existing = cache.get(cache_key)
        if isinstance(existing, dict) and existing.get("status") == "ready":
            return Response(existing, status=status.HTTP_200_OK)

        pending_payload = {
            "status": "pending",
            "job_id": job_id,
            "routes": [],
            "detail": "",
        }
        if not isinstance(existing, dict) or existing.get("status") != "pending":
            cache.set(
                cache_key,
                pending_payload,
                timeout=app_settings.ROUTE_JOB_TTL_SECONDS,
            )
            queue_task(
                fetch_route_suggestions_task,
                job_id,
                origin.y,
                origin.x,
                destination.y,
                destination.x,
                profile,
                limit,
                # The pending job cache entry already coalesces concurrent
                # requests. Disable the task-level idempotency guard: its
                # deterministic job_id key would otherwise block retries for
                # an hour after a job fails or its pending entry expires.
                task_config=TaskConfig(
                    short_term=False,
                    on_commit=True,
                    ignore_results=True,
                ),
            )

        return Response(pending_payload, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=["post"], url_path="suggest")
    def suggest(self, request):
        """
        Suggest routes using saved ``TransitAddress`` IDs.
        """
        serializer = RouteSuggestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        address_model = get_transit_address_model()
        origin = get_object_or_404(
            address_model.available_objects, pk=data["origin_id"]
        )
        destination = get_object_or_404(
            address_model.available_objects, pk=data["destination_id"]
        )
        return self._suggest_for_points(origin.point, destination.point, data["limit"])

    @action(detail=False, methods=["post"], url_path="suggest-by-coordinates")
    def suggest_by_coordinates(self, request):
        """
        Suggest routes directly from raw WGS84 coordinate pairs without saved addresses.
        """
        serializer = RouteSuggestByCoordinatesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        origin = Point(
            data["origin"]["longitude"], data["origin"]["latitude"], srid=4326
        )
        destination = Point(
            data["destination"]["longitude"],
            data["destination"]["latitude"],
            srid=4326,
        )
        return self._suggest_for_points(origin, destination, data["limit"])

    @action(
        detail=False,
        methods=["get"],
        url_path=r"suggest/(?P<job_id>[0-9a-f]{24})",
    )
    def suggest_status(self, request, job_id: str):
        """
        Poll the status and result of an async route-suggestion job.
        """
        payload = cache.get(route_job_cache_key(job_id))
        if payload is None:
            return Response(
                {"detail": "Route suggestion job not found or expired."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(payload, status=status.HTTP_200_OK)
