# Transit App Models — Analysis & Technical Specification

**Feature:** Transit App Models (Issue #220, Parent Issue #204)
**Author:** Antigravity Agent
**Date:** 2026-12-01
**Status:** Implemented (Phases 1-3)

---

## 1. Feature Goals & Scope

Design and implement the core transit data layer for LoadShare:
- **Models:** `TransitAddress`, `CargoCategory`, `TransitTrip`, `TransitOrder`, `TransitCargo`, `CargoDocument`, `OrderStatusEvent`, plus a minimal `Vehicle` stub model to unblock migrations.
- **Abstract Architecture:** Follow core/host convention with all fields, constraints, methods in `apps.transit.models_abstract.py` and concrete swappable classes in `apps.transit.models.py`.
- **Configurable Customer:** All customer ForeignKeys reference `settings.CRM_CUSTOMER_MODEL` (resolved dynamically via `core.apps.crm.get_customer_model`), with zero hardcoded imports.
- **Relational Integrity:**
  - `TransitOrder.trip` is a standard `ForeignKey(settings.TRANSIT_TRIP_MODEL, on_delete=PROTECT)` allowing multiple orders per trip (no OneToOne).
  - All address references use `on_delete=PROTECT` and reject in-place edits once referenced.
  - Recipient identity is captured as an immutable snapshot (`recipient_name`, `recipient_phone`) on `TransitOrder`.
  - Check constraints enforce capacity (`0 <= remaining_weight_kg <= total_weight_kg`), route points (`origin != destination`), and hold expiry (`status == 'requested' ==> hold_expires_at is not null`).
- **OTP Security:** `TransitOrder.delivery_otp` stores an order-UUID-salted HMAC-SHA256 digest via `TransitOrder.objects.create_delivery_otp` / `validate_delivery_otp`; `DirtyFieldsMixin` enforces `app_settings.MAX_OTP_ATTEMPTS` on save (Redis migration tracked in Core Issue #37).
- **Data Seed:** Admin-editable `CargoCategory` seeded by `CargoCategoryFixtureSeeder` (`is_fixture=True`) backed by JSON fixtures.

### Out of Scope for this Subtask
- Order booking service layer, state machine transitions, and capacity locking (Issue #204 service layer).
- DriverProfile and detailed Vehicle KYC models (separate subtask).
- PostGIS route-matching query logic (`ST_DWithin`, `ST_LineLocatePoint`).
- REST API views, serializers, push notifications, and Celery beat expiry workers.

---

## 2. Models & Database Schema

### 2.1 Base Model Inheritance
All models subclass `core.utils.models.BaseModel`:
- Primary Key: `id` (UUIDv4)
- Timestamps: `created` and `modified` (core `TimeStampedModel` field names kept as-is without redundant aliases)
- Soft Delete: `is_removed`, `removed_by`
- `OrderStatusEvent` subclasses `UUIDModel` + `TimeStampedModel` as an append-only audit trail (never soft-deleted or updated).

---

### 2.2 Models Specification

#### 1. `TransitAddress`
Represents physical locations for trip departure/arrival and parcel pickup/dropoff.
- **Fields:**
  - `point`: `PointField(geography=True, srid=4326)` (GiST index)
  - `line1`: `CharField(max_length=255)`
  - `line2`: `CharField(max_length=255, blank=True)`
  - `landmark`: `CharField(max_length=255, blank=True)`
  - `city`: `CharField(max_length=100)`
  - `state`: `CharField(max_length=100)`
  - `pincode`: `CharField(max_length=10)`
  - `country`: `CharField(max_length=2, default="IN")`
  - `geocoder_place_id`: `CharField(max_length=255, blank=True)`
- **Behavior:** Immutable once referenced. Updates create a new row.

#### 2. `CargoCategory`
Catalogue of transportable cargo types. Behavior hangs off flags, not hardcoded slugs.
- **Fields:**
  - `code`: `SlugField(max_length=50, unique=True)`
  - `name`: `CharField(max_length=100)`
  - `is_hazardous`: `BooleanField(default=False)`
  - `is_perishable`: `BooleanField(default=False)`
  - `requires_description`: `BooleanField(default=False)` (true for `other`)
  - `requires_review`: `BooleanField(default=False)` (true for `other`)
  - `is_active`: `BooleanField(default=True)`
- **Seed Data:** General goods, Electronics and appliances, Apparel and textiles, Packaged food (non-perishable), Perishables, Building material, Machinery and spare parts, Documents and small parcels, Furniture, Agricultural produce, Other.

#### 3. `Vehicle` (Stub Model)
Minimal stub model to unblock `TransitTrip.vehicle` ForeignKey foreign key constraints ahead of the dedicated vehicle/KYC subtask.
- **Fields:**
  - `registration_number`: `CharField(max_length=32, unique=True)`
  - `make_model`: `CharField(max_length=128, blank=True)`
  - `capacity_weight_kg`: `DecimalField(max_digits=8, decimal_places=2, default=0.00)`
  - `is_active`: `BooleanField(default=True)`

#### 4. `TransitTrip`
Trip published by a driver with route geometry and offered capacity.
- **Enums:**
  - `TripStatus`: `draft`, `published`, `in_transit`, `completed`, `cancelled`
- **Fields:**
  - `driver`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=PROTECT, related_name="driven_trips")`
  - `vehicle`: `ForeignKey("transit.Vehicle", on_delete=PROTECT, related_name="trips")`
  - `origin`: `ForeignKey("transit.TransitAddress", on_delete=PROTECT, related_name="trips_originating")`
  - `destination`: `ForeignKey("transit.TransitAddress", on_delete=PROTECT, related_name="trips_terminating")`
  - `path`: `LineStringField(geography=True, srid=4326, null=True, blank=True)`
  - `departure_at`: `DateTimeField`
  - `eta`: `DateTimeField(null=True, blank=True)`
  - `total_weight_kg`: `DecimalField(max_digits=8, decimal_places=2)`
  - `remaining_weight_kg`: `DecimalField(max_digits=8, decimal_places=2)`
  - `price_per_kg`: `DecimalField(max_digits=10, decimal_places=2)`
  - `max_detour_km`: `PositiveSmallInteger(default=5)`
  - `allows_hazardous`: `BooleanField(default=False)`
  - `excluded_categories`: `ManyToManyField("transit.CargoCategory", blank=True, related_name="excluded_from_trips")`
  - `status`: `CharField(max_length=20, choices=TripStatus.choices, default=TripStatus.DRAFT)`
- **Constraints:**
  - `CheckConstraint(check=Q(remaining_weight_kg__gte=0), name="chk_trip_remaining_weight_non_negative")`
  - `CheckConstraint(check=Q(remaining_weight_kg__lte=F("total_weight_kg")), name="chk_trip_remaining_weight_le_total")`
  - `CheckConstraint(check=~Q(origin=F("destination")), name="chk_trip_origin_diff_dest")`
- **Indexes:**
  - `Index(fields=["status", "departure_at"])`
  - `Index(fields=["driver"])`
  - GiST index on `path`

#### 5. `TransitOrder`
Parcel booking on a trip.
- **Enums:**
  - `OrderStatus`: `requested`, `accepted`, `picked_up`, `delivered`, `rejected`, `expired`, `cancelled`
- **Fields:**
  - `trip`: `ForeignKey("transit.TransitTrip", on_delete=PROTECT, related_name="orders")`
  - `shipper`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=PROTECT, related_name="shipped_orders")`
  - `recipient_name`: `CharField(max_length=150)`
  - `recipient_phone`: `CharField(max_length=15)` (E.164 snapshot)
  - `recipient`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="received_orders")`
  - `pickup`: `ForeignKey("transit.TransitAddress", on_delete=PROTECT, related_name="pickup_orders")`
  - `drop`: `ForeignKey("transit.TransitAddress", on_delete=PROTECT, related_name="drop_orders")`
  - `total_weight_kg`: `DecimalField(max_digits=8, decimal_places=2)`
  - `price`: `DecimalField(max_digits=10, decimal_places=2)`
  - `status`: `CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.REQUESTED)`
  - `hold_expires_at`: `DateTimeField(null=True, blank=True)`
  - `delivery_otp`: `CharField(max_length=6, blank=True)`
  - `otp_attempts`: `PositiveSmallInteger(default=0)`
  - `needs_ops_review`: `BooleanField(default=False)`
  - `reviewed_by`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_orders")`
  - `reviewed_at`: `DateTimeField(null=True, blank=True)`
  - `idempotency_key`: `CharField(max_length=64, null=True, blank=True)`
- **Constraints:**
  - `CheckConstraint(check=~Q(status="requested") | Q(hold_expires_at__isnull=False), name="chk_order_requested_has_hold_expiry")`
  - `UniqueConstraint(fields=["shipper", "idempotency_key"], name="uniq_order_shipper_idempotency_key", condition=Q(idempotency_key__isnull=False))`
- **Indexes:**
  - `Index(fields=["trip", "status"])`
  - `Index(fields=["shipper", "status"])`
  - Partial index on `recipient, status` where `recipient is not null`
  - Partial index on `hold_expires_at` where `status = 'requested'`
  - Partial index on `needs_ops_review` where `needs_ops_review = True and reviewed_at is null`

#### 6. `TransitCargo`
Line item belonging to an order.
- **Fields:**
  - `order`: `ForeignKey("transit.TransitOrder", on_delete=CASCADE, related_name="cargo_items")`
  - `category`: `ForeignKey("transit.CargoCategory", on_delete=PROTECT, related_name="cargo_items")`
  - `description`: `CharField(max_length=255)`
  - `weight_kg`: `DecimalField(max_digits=8, decimal_places=2)`
  - `pieces`: `PositiveIntegerField(default=1)`
  - `declared_value`: `DecimalField(max_digits=10, decimal_places=2, default=0.00)`
  - `currency`: `CharField(max_length=3, default="INR")`
  - `is_fragile`: `BooleanField(default=False)`
  - `is_hazardous`: `BooleanField(default=False)`

#### 7. `CargoDocument`
Documents attached to orders or individual cargo items.
- **Enums:**
  - `DocType`: `invoice`, `eway_bill`, `lr_note`, `other`
- **Fields:**
  - `order`: `ForeignKey("transit.TransitOrder", on_delete=CASCADE, related_name="documents")`
  - `cargo`: `ForeignKey("transit.TransitCargo", on_delete=CASCADE, null=True, blank=True, related_name="documents")`
  - `file`: `FileField(upload_to="transit/documents/%Y/%m/")`
  - `doc_type`: `CharField(max_length=20, choices=DocType.choices)`
  - `name`: `CharField(max_length=255)`
  - `reference_number`: `CharField(max_length=50, blank=True)`
  - `valid_until`: `DateTimeField(null=True, blank=True)`
  - `uploaded_by`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=PROTECT, related_name="uploaded_cargo_documents")`
  - `is_verified`: `BooleanField(default=False)`

#### 8. `OrderStatusEvent`
Immutable append-only audit trail.
- **Fields:**
  - `order`: `ForeignKey("transit.TransitOrder", on_delete=CASCADE, related_name="events")`
  - `from_status`: `CharField(max_length=20, blank=True)`
  - `to_status`: `CharField(max_length=20)`
  - `actor`: `ForeignKey(settings.CUSTOMER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_status_events")`
  - `role`: `CharField(max_length=10)` (`shipper`, `driver`, `system`)
  - `reason`: `TextField(blank=True)`

---

## 3. Architecture & Infrastructure Analysis

### 3.1 PostGIS & GDAL Support (Approved Architecture)
- **Resolved State:**
  - Postgres container (`compose/local/backend/postgres/Dockerfile`) installs `postgresql-14-postgis-3` and `postgresql-14-postgis-3-scripts`.
  - Django container (`compose/local/backend/django/Dockerfile`) installs `gdal-bin`, `libgdal-dev`, and `libgeos-c1t64`.
  - Django settings (`backend/config/settings/base.py`) set `ORIGINAL_BACKEND = "django.contrib.gis.db.backends.postgis"` and include `django.contrib.gis`.
  - `apps.transit` `0001_initial` migration runs `CREATE EXTENSION IF NOT EXISTS postgis SCHEMA public;` so PostGIS types (`PointField`, `LineStringField`) and GiST indexes work cleanly across dev, test, and fresh environments.

---

## 4. Resolved Decisions & Specifications

| # | Question / Decision | Resolution |
|---|---------------------|------------|
| 1 | **PostGIS & GDAL Container Dependencies** | **Approved (Option A)**: Installed PostGIS 3 on Postgres 14 and GDAL/GEOS on Django, configured `ORIGINAL_BACKEND = "django.contrib.gis.db.backends.postgis"`. |
| 2 | **Does `needs_ops_review` block `ACCEPTED`?** | No at model level; flag is set automatically on order cargo items with `requires_review`. Transition blocking will be handled in the service layer (Issue #204). |
| 3 | **Recipient auto-linking vs snapshot** | `recipient_name` and `recipient_phone` are mandatory snapshots. `recipient` FK is nullable (`SET_NULL`) and only linked when explicitly chosen/verified. |
| 4 | **Vehicle model dependency** | Minimal stub `Vehicle` model in `apps.transit` unblocks `TransitTrip.vehicle` FK migrations until the DriverProfile/Vehicle subtask lands. |
| 5 | **Timestamp naming** | **Approved**: Keep core `BaseModel` field names (`created`, `modified`) without extra `created_at` / `updated_at` aliases. |
