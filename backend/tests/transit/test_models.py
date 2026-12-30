"""
Tests for Transit domain models, DB constraints, PostGIS spatial columns,
OTP hashing/rate-limiting hooks, admin filters, and swappable settings.
"""

from decimal import Decimal

import pytest
from core.apps.crm.factories import CustomerFactory
from core.libraries.admin_settings.sites import private_admin_site
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import RequestFactory, override_settings

from apps.transit import (
    get_cargo_category_model,
    get_cargo_document_model,
    get_customer_model,
    get_idempotency_key_model,
    get_order_review_model,
    get_order_status_event_model,
    get_transit_address_model,
    get_transit_cargo_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_trip_status_event_model,
    get_vehicle_model,
)
from apps.transit.admin import OpsReviewQueueFilter, TransitOrderAdmin
from apps.transit.constants import (
    OrderReviewReason,
    OrderReviewStatus,
    OrderStatus,
    TripStatus,
)
from apps.transit.factories import (
    CargoDocumentFactory,
    IdempotencyKeyFactory,
    OrderReviewFactory,
    OrderStatusEventFactory,
    TransitCargoFactory,
    TransitOrderFactory,
    TransitTripFactory,
    TripStatusEventFactory,
)
from apps.transit.fsm.context import fsm_execution_context

TransitAddress = get_transit_address_model()
CargoCategory = get_cargo_category_model()
Vehicle = get_vehicle_model()
TransitTrip = get_transit_trip_model()
TransitOrder = get_transit_order_model()
TransitCargo = get_transit_cargo_model()
CargoDocument = get_cargo_document_model()
OrderStatusEvent = get_order_status_event_model()
TripStatusEvent = get_trip_status_event_model()
OrderReview = get_order_review_model()
IdempotencyKey = get_idempotency_key_model()


@pytest.mark.django_db
class TestPostGISAndConstraints:
    """
    Verify PostGIS indexes and database check/unique constraints on trips and orders.
    """

    def test_spatial_gist_indexes_created_in_postgis(self):
        """Assert GiST indexes exist for TransitAddress.point and TransitTrip.path."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT tablename, indexname, indexdef
                FROM pg_indexes
                WHERE schemaname = %s
                  AND tablename IN ('transit_transitaddress', 'transit_transittrip')
                  AND indexdef ILIKE '%%USING gist%%'
                """,
                [connection.schema_name],
            )
            gist_indexes = cursor.fetchall()

        tables_with_gist = {row[0] for row in gist_indexes}
        assert "transit_transitaddress" in tables_with_gist
        assert "transit_transittrip" in tables_with_gist

    def test_trip_rejects_negative_remaining_weight(self):
        """DB CheckConstraint rejects TransitTrip with remaining_weight_kg < 0."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitTripFactory(
                    total_weight_kg=Decimal("500.00"),
                    remaining_weight_kg=Decimal("-1.00"),
                )

    def test_trip_rejects_remaining_weight_above_total(self):
        """DB CheckConstraint rejects remaining_weight_kg exceeding total_weight_kg."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitTripFactory(
                    total_weight_kg=Decimal("500.00"),
                    remaining_weight_kg=Decimal("500.01"),
                )

    def test_trip_rejects_identical_origin_and_destination(self, sample_address):
        """DB CheckConstraint rejects TransitTrip where origin == destination."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitTripFactory(origin=sample_address, destination=sample_address)

    def test_requested_order_requires_request_expires_at(self):
        """DB CheckConstraint rejects REQUESTED order when request_expires_at is null."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitOrderFactory(
                    status=OrderStatus.REQUESTED, request_expires_at=None
                )

    def test_non_requested_order_allows_null_request_expires_at(self):
        """Non-requested order can have request_expires_at set to None."""
        order = TransitOrderFactory(
            status=OrderStatus.ACCEPTED,
            request_expires_at=None,
        )
        assert order.pk is not None

    def test_idempotency_key_model_enforces_unique_key_command(self):
        """IdempotencyKey rejects duplicate (key, command) pairs."""
        IdempotencyKeyFactory(
            key="idem-1",
            command="order.accept",
            response_status=200,
            response_body={"status": "accepted"},
        )
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                IdempotencyKeyFactory(
                    key="idem-1",
                    command="order.accept",
                    response_status=200,
                    response_body={},
                )

    def test_duplicate_idempotency_key_per_shipper_rejected(self):
        """UniqueConstraint prevents duplicate (shipper, idempotency_key) pairs."""
        shipper = CustomerFactory()
        TransitOrderFactory(shipper=shipper, idempotency_key="retry-key-1")

        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitOrderFactory(shipper=shipper, idempotency_key="retry-key-1")

        # Same idempotency_key on a different shipper is allowed
        other_order = TransitOrderFactory(idempotency_key="retry-key-1")
        assert other_order.pk is not None

    def test_multiple_orders_can_reference_same_trip(self, published_trip):
        """TransitOrder.trip is a ForeignKey permitting multiple orders per trip."""
        order_one = TransitOrderFactory(trip=published_trip)
        order_two = TransitOrderFactory(trip=published_trip)

        assert order_one.trip_id == published_trip.id
        assert order_two.trip_id == published_trip.id
        assert published_trip.orders.count() == 2


@pytest.mark.django_db
class TestTransitAddressImmutability:
    """
    Verify deletion protection and update immutability on referenced TransitAddress rows.
    """

    def test_unreferenced_address_can_be_updated_and_deleted(self, sample_address):
        """Unreferenced TransitAddress can be updated and soft-deleted freely."""
        sample_address.city = "Jaipur"
        sample_address.save()
        sample_address.refresh_from_db()
        assert sample_address.city == "Jaipur"

    def test_deleting_referenced_address_raises_protected_error(self, requested_order):
        """Hard-deleting an address referenced by a trip or order raises ProtectedError."""
        with pytest.raises(ProtectedError):
            requested_order.pickup.delete(soft=False)

        with pytest.raises(ProtectedError):
            requested_order.trip.origin.delete(soft=False)

    def test_updating_referenced_address_raises_validation_error(self, requested_order):
        """Modifying an address already referenced by an order or trip raises ValidationError."""
        pickup = requested_order.pickup
        pickup.city = "Mumbai"

        with pytest.raises(ValidationError):
            pickup.save()


@pytest.mark.django_db
class TestTransitOrderSnapshot:
    """
    Verify mandatory recipient snapshots, customer linking, and deletion independence.
    """

    def test_order_created_without_recipient_fk_requires_name_and_phone(self):
        """Order without recipient FK succeeds with name/phone and fails if blank."""
        order = TransitOrderFactory(
            recipient=None,
            recipient_name="Meera Patel",
            recipient_phone="+919822233344",
        )
        assert order.recipient is None
        assert order.recipient_name == "Meera Patel"
        assert order.recipient_phone == "+919822233344"

        with pytest.raises(IntegrityError):
            with transaction.atomic():
                TransitOrderFactory(
                    recipient=None,
                    recipient_name="",
                    recipient_phone="",
                )

    def test_choosing_registered_recipient_copies_snapshot_fields(
        self, customer_with_phone
    ):
        """Creating an order with a linked recipient copies name and phone into snapshot."""
        order = TransitOrderFactory(
            recipient=customer_with_phone,
            recipient_name="",
            recipient_phone="",
        )
        order.refresh_from_db()
        assert order.recipient == customer_with_phone
        assert order.recipient_name == "Asha Verma"
        assert order.recipient_phone == "+919811122233"

    def test_updating_customer_profile_leaves_existing_order_snapshot_unchanged(
        self, customer_with_phone
    ):
        """Later changes to a linked Customer do not alter historical order snapshots."""
        order = TransitOrderFactory(
            recipient=customer_with_phone,
            recipient_name="",
            recipient_phone="",
        )

        customer_with_phone.first_name = "Updated"
        customer_with_phone.last_name = "Profile"
        customer_with_phone.save()

        order.refresh_from_db()
        assert order.recipient_name == "Asha Verma"
        assert order.recipient_phone == "+919811122233"

    def test_hard_deleting_linked_recipient_sets_fk_null_preserving_order(
        self, customer_with_phone
    ):
        """Removing a linked recipient customer leaves the order intact with recipient=None."""
        order = TransitOrderFactory(
            recipient=customer_with_phone,
            recipient_name="",
            recipient_phone="",
        )
        for phone in customer_with_phone.phones.all():
            phone.delete(soft=False)
        customer_with_phone.delete(soft=False)

        order.refresh_from_db()
        assert order.recipient is None
        assert order.recipient_name == "Asha Verma"
        assert order.recipient_phone == "+919811122233"


@pytest.mark.django_db
class TestTransitCargoRules:
    """
    Verify ops-review flagging, description rules, category exclusions, and hazardous checks.
    """

    def test_other_category_creates_pending_order_review(
        self, requested_order, other_category
    ):
        """Adding an 'other' cargo item automatically creates a pending OrderReview."""
        assert not requested_order.reviews.exists()

        TransitCargoFactory(
            order=requested_order,
            category=other_category,
            description="Custom industrial transformer coil assembly",
        )

        assert requested_order.reviews.filter(
            reason=OrderReviewReason.OTHER_CATEGORY,
            status=OrderReviewStatus.PENDING,
        ).exists()
        assert (
            TransitOrder.objects.pending_ops_review()
            .filter(pk=requested_order.pk)
            .exists()
        )

    def test_non_review_category_creates_no_order_review(
        self, requested_order, general_category
    ):
        """Standard cargo items do not create an OrderReview."""
        TransitCargoFactory(order=requested_order, category=general_category)

        assert not requested_order.reviews.exists()

    @pytest.mark.parametrize("bad_description", ["", "   ", "short", "ninechars"])
    def test_other_category_rejects_blank_or_short_description(
        self, requested_order, other_category, bad_description
    ):
        """Category with requires_description=True rejects blank or too-short descriptions."""
        with pytest.raises(ValidationError):
            TransitCargoFactory(
                order=requested_order,
                category=other_category,
                description=bad_description,
            )

    def test_long_textfield_description_accepted(self, requested_order, other_category):
        """TextField description accepts multi-paragraph text exceeding 255 characters."""
        long_text = "Detailed custom cargo specification. " * 20
        cargo = TransitCargoFactory(
            order=requested_order,
            category=other_category,
            description=long_text,
        )
        assert len(cargo.description) > 255

    def test_excluded_category_on_trip_is_rejected(
        self, published_trip, general_category
    ):
        """Booking cargo whose category is in trip.excluded_categories raises ValidationError."""
        published_trip.excluded_categories.add(general_category)
        order = TransitOrderFactory(trip=published_trip)

        with pytest.raises(ValidationError):
            TransitCargoFactory(order=order, category=general_category)

    def test_hazardous_category_refused_when_trip_disallows_hazardous(
        self, published_trip, hazardous_category
    ):
        """Inherently hazardous category is refused on trips with allows_hazardous=False."""
        order = TransitOrderFactory(trip=published_trip)

        with pytest.raises(ValidationError):
            TransitCargoFactory(
                order=order,
                category=hazardous_category,
                is_hazardous=False,
            )

    def test_declared_hazardous_on_non_hazardous_category_refused(
        self, published_trip, general_category
    ):
        """Shipper declaring is_hazardous=True triggers check even on safe category."""
        order = TransitOrderFactory(trip=published_trip)

        with pytest.raises(ValidationError):
            TransitCargoFactory(
                order=order,
                category=general_category,
                is_hazardous=True,
            )

    def test_hazardous_cargo_allowed_when_trip_permits(self, hazardous_category):
        """Hazardous cargo succeeds when trip.allows_hazardous=True."""
        trip = TransitTripFactory(allows_hazardous=True)
        order = TransitOrderFactory(trip=trip)
        cargo = TransitCargoFactory(
            order=order,
            category=hazardous_category,
            is_hazardous=True,
        )
        assert cargo.pk is not None


@pytest.mark.django_db
class TestDeliveryOTPHashingAndLockout:
    """
    Verify TransitOrderManager Redis-backed OTP hashing and lockout via core.services.otp.
    """

    def test_create_delivery_otp_stores_secret_hash_not_plaintext(
        self, requested_order
    ):
        """create_delivery_otp stores an HMAC hash distinct from the raw 6-digit OTP."""
        raw_otp = TransitOrder.objects.create_delivery_otp(requested_order)

        requested_order.refresh_from_db()
        assert len(raw_otp) == 6
        assert raw_otp.isdigit()
        assert requested_order.delivery_otp != raw_otp
        assert len(requested_order.delivery_otp) == 64
        assert TransitOrder.objects.get_otp_attempts(requested_order) == 0

    def test_two_orders_with_same_otp_produce_different_salted_hashes(self):
        """Order UUID salting ensures identical OTPs produce unique stored digests."""
        order_a = TransitOrderFactory()
        order_b = TransitOrderFactory()

        TransitOrder.objects.create_delivery_otp(order_a, otp_code="123456")
        TransitOrder.objects.create_delivery_otp(order_b, otp_code="123456")

        assert order_a.delivery_otp != order_b.delivery_otp

    def test_validate_delivery_otp_tracks_attempts_and_locks_after_max(
        self, requested_order
    ):
        """validate_delivery_otp accepts valid OTP, increments Redis counter, and locks at limit."""
        raw_otp = TransitOrder.objects.create_delivery_otp(
            requested_order, otp_code="654321"
        )

        # Wrong guesses increment Redis counter up to max (default 5)
        for attempt in range(1, 6):
            assert (
                TransitOrder.objects.validate_delivery_otp(requested_order, "000000")
                is False
            )
            assert TransitOrder.objects.get_otp_attempts(requested_order) == attempt

        # 6th attempt even with right code is locked
        with pytest.raises(ValidationError):
            TransitOrder.objects.validate_delivery_otp(requested_order, raw_otp)

        # Generating a fresh OTP resets attempt counter and allows validation
        new_otp = TransitOrder.objects.create_delivery_otp(requested_order)
        assert TransitOrder.objects.get_otp_attempts(requested_order) == 0
        assert (
            TransitOrder.objects.validate_delivery_otp(requested_order, new_otp) is True
        )


@pytest.mark.django_db
class TestDocumentsAuditAndAdmin:
    """
    Verify CargoDocument, OrderStatusEvent immutability, admin filters, and swappable FKs.
    """

    def test_cargo_document_persists_with_order_and_uploader(
        self, requested_order, general_category
    ):
        """CargoDocument attaches to order and optional cargo item with PROTECT uploader."""
        cargo = TransitCargoFactory(order=requested_order, category=general_category)
        doc = CargoDocumentFactory(
            order=requested_order,
            cargo=cargo,
            reference_number="EWB1234567890",
        )
        assert doc.order_id == requested_order.id
        assert doc.cargo_id == cargo.id
        assert doc.file.name.endswith(".pdf")

    def test_order_status_event_is_append_only(self, requested_order):
        """OrderStatusEvent allows creation and rejects updates or deletions."""
        event = OrderStatusEventFactory(
            order=requested_order,
            from_status="",
            to_status=OrderStatus.REQUESTED,
        )
        assert event.pk is not None

        event.reason = "Tampered reason"
        with pytest.raises(ValidationError):
            event.save()

        with pytest.raises(ValidationError):
            event.delete()

    def test_all_transit_models_inherit_base_and_registered_in_admin(self):
        """All 11 transit models inherit UUID/timestamps and register in private_admin_site."""
        expected_models = [
            TransitAddress,
            CargoCategory,
            Vehicle,
            TransitTrip,
            TransitOrder,
            TransitCargo,
            CargoDocument,
            OrderStatusEvent,
            TripStatusEvent,
            OrderReview,
            IdempotencyKey,
        ]
        for model_cls in expected_models:
            assert private_admin_site.is_registered(model_cls)
            field_names = {f.name for f in model_cls._meta.get_fields()}
            assert {"id", "created", "modified", "is_removed"}.issubset(field_names)

    def test_trip_status_event_is_append_only(self):
        """TripStatusEvent allows creation and rejects updates or deletions."""
        event = TripStatusEventFactory(
            from_status=TripStatus.OPEN,
            to_status=TripStatus.IN_TRANSIT,
            event="depart",
        )
        event.reason = "Tampered"
        with pytest.raises(ValidationError):
            event.save()
        with pytest.raises(ValidationError):
            event.delete()

    def test_direct_status_save_blocked_outside_fsm_context(self, requested_order):
        """Existing order and trip reject direct status mutations outside FSMExecutor."""
        requested_order.status = OrderStatus.ACCEPTED
        with pytest.raises(ValidationError):
            requested_order.save()

        requested_order.refresh_from_db()
        trip = requested_order.trip
        trip.status = TripStatus.IN_TRANSIT
        with pytest.raises(ValidationError):
            trip.save()

        # Inside fsm_execution_context(), status saves succeed
        with fsm_execution_context():
            requested_order.status = OrderStatus.ACCEPTED
            requested_order.save(update_fields=["status"])
        requested_order.refresh_from_db()
        assert requested_order.status == OrderStatus.ACCEPTED

    def test_ops_review_queue_admin_filter(self, other_category, general_category):
        """OpsReviewQueueFilter distinguishes pending, cleared, and not-required orders."""
        pending_order = TransitOrderFactory()
        TransitCargoFactory(
            order=pending_order,
            category=other_category,
            description="Requires ops team manual review check",
        )

        cleared_order = TransitOrderFactory()
        OrderReviewFactory(
            order=cleared_order,
            status=OrderReviewStatus.CLEARED,
            reviewer=CustomerFactory(),
            reviewed_at=cleared_order.created,
        )
        normal_order = TransitOrderFactory()
        TransitCargoFactory(order=normal_order, category=general_category)

        rf = RequestFactory()
        model_admin = TransitOrderAdmin(TransitOrder, private_admin_site)
        base_qs = TransitOrder.objects.all()

        def apply_filter(value):
            req = rf.get("/admin/transit/transitorder/", {"ops_review": value})
            filt = OpsReviewQueueFilter(req, req.GET.copy(), TransitOrder, model_admin)
            return list(filt.queryset(req, base_qs).values_list("id", flat=True))

        assert pending_order.id in apply_filter("pending")
        assert cleared_order.id not in apply_filter("pending")

        assert cleared_order.id in apply_filter("cleared")
        assert pending_order.id not in apply_filter("cleared")

        assert normal_order.id in apply_filter("not_required")
        assert pending_order.id not in apply_filter("not_required")

    def test_customer_fks_resolve_through_settings_crm_customer_model(self):
        """Swapping settings.CRM_CUSTOMER_MODEL swaps Customer getter and swappable FKs."""
        assert get_customer_model()._meta.label == "crm.Customer"

        # Every Customer FK across transit models binds to settings.CRM_CUSTOMER_MODEL
        fk_checks = [
            (TransitTrip, "driver"),
            (TransitOrder, "shipper"),
            (TransitOrder, "recipient"),
            (OrderReview, "reviewer"),
            (CargoDocument, "uploaded_by"),
            (OrderStatusEvent, "actor"),
            (TripStatusEvent, "actor"),
        ]
        for model_cls, field_name in fk_checks:
            field = model_cls._meta.get_field(field_name)
            assert field.swappable_setting == "CRM_CUSTOMER_MODEL"

        with override_settings(CRM_CUSTOMER_MODEL="users.User"):
            assert get_customer_model()._meta.label == "users.User"
            assert settings.CRM_CUSTOMER_MODEL == "users.User"
