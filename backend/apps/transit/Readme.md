# Transit Application (`apps.transit`)

Domain data models, Order & Trip finite-state machines, transactional services, Redis-backed OTP validation, DRF ViewSets, Celery timeout sweeps, fixture seeders, and Django Admin configuration for LoadShare's route-based parcel logistics.

---

## 1. Models & Schema Overview

All concrete models subclass abstract bases organized under `apps/transit/models_abstract/` (`transit_address.py`, `transit_cargo.py`, `transit_order.py`, `transit_trip.py`, `transit_vehicle.py`, re-exported via `models_abstract/__init__.py`). They inherit `core.utils.models.BaseModel` (UUID primary key `id`, `created`, `modified`, `is_removed`, `removed_by`), declare `swappable` settings targets, and must be accessed via dynamic getters exported from `apps.transit`. All customer foreign keys target `settings.CRM_CUSTOMER_MODEL`.

| Model | Summary | Key Rules & Constraints |
|---|---|---|
| `TransitAddress` | Inherits `AbstractAddress` + PostGIS `PointField(geography=True, srid=4326)` with GiST index | Immutable once referenced; referenced FKs use `on_delete=PROTECT` |
| `CargoCategory` | Admin-editable goods catalogue seeded by fixture seeder | Behavior hangs off boolean flags (`is_hazardous`, `is_perishable`, `requires_description`, `requires_review`) |
| `Vehicle` | Minimal stub model unblocking `TransitTrip.vehicle` FK | Full `DriverProfile`/`Vehicle` KYC lives in a separate task |
| `TransitTrip` | Driver-published route (`open`, `in_transit`, `completed`, `cancelled`) | Direct `status` writes blocked outside `fsm_execution_context()`; `0 <= remaining_weight_kg <= total_weight_kg`; `origin != destination` |
| `TransitOrder` | Parcel booking (`payment_pending`, `requested`, `accepted`, `picked_up`, `delivered`, `rejected`, `expired`, `cancelled`, `bounced`) | Direct `status` writes blocked outside `fsm_execution_context()`; `requested => request_expires_at` not null; non-empty recipient snapshot; sweep indexes |
| `TransitCargo` | Order line items (`TextField` description) | Rejects short descriptions when `requires_description`; enforces `excluded_categories` & `allows_hazardous`; creates pending `OrderReview` when `requires_review` |
| `CargoDocument` | Tenant-scoped shipping/KYC file uploads (`reference_number` max 20 chars) | Attached to order and optionally one cargo item; `uploaded_by` protected |
| `OrderReview` | Operations triage queue (`bounced` / `other_category`) | Status: `pending`, `cleared`, `rejected`; pending review blocks `OrderService.accept` |
| `OrderStatusEvent` | Append-only audit log of order status transitions | Rejects updates and deletions in `save()` / `delete()`; links `caused_by` -> `TripStatusEvent` |
| `TripStatusEvent` | Append-only audit log of trip status transitions | Rejects updates and deletions in `save()` / `delete()` |
| `IdempotencyKey` | Stored `(key, command)` response cache for replay | Unique `(key, command)` constraint |

---

## 2. State Machines & Service Architecture

```mermaid
flowchart TB
    subgraph CALLERS["Callers"]
        API["DRF API<br/>(driver / shipper)"]
        ADMIN["Django admin<br/>(actions call services)"]
        CRON["Celery beat<br/>(timeout sweeps)"]
        WH["Razorpay webhook"]
    end

    subgraph SERVICES["Service layer — owns transaction + lock order"]
        OS["OrderService<br/>create / accept / reject / cancel<br/>pickup / deliver"]
        TS["TripService<br/>create / depart / complete / cancel"]
        PS["PaymentService.on_webhook"]
    end

    subgraph CORE["FSM core"]
        EX["Single executor<br/>idempotency → source → actor<br/>→ guards → effects → status → event"]
        OT["Order transition table"]
        TT["Trip transition table"]
    end

    DB[("Postgres<br/>status + status events")]
    CEL["Celery<br/>notify · refund · hooks"]

    API --> OS & TS
    ADMIN --> OS & TS
    CRON --> OS
    WH --> PS
    PS --> OS
    OS & TS --> EX
    EX --> OT & TT
    EX --> DB
    EX --> CEL
```

- **Strict lock order**: Every service acquires `select_for_update()` on `TransitTrip` first, then `TransitOrder` rows ordered by `id`.
- **Order & Trip tables**: Defined declaratively in `apps/transit/fsm/tables.py` (`ORDER_TRANSITIONS`, `TRIP_TRANSITIONS`) with `OrderGuards`, `TripGuards`, and `OrderEffects` (`# TODO(rules-engine)` for future core migration).
- **Post-commit dispatch**: Notifications, refunds, and `ClassRegistry` lifecycle hooks (`hook_registry`: `on_cancel_penalty`, `on_bounce_penalty`, `on_delivered`) are queued via `queue_task(..., on_commit=True)`.

### Order State Machine

```mermaid
stateDiagram-v2
    direction TB

    [*] --> PAYMENT_PENDING : create — pay-first (shipper)
    [*] --> REQUESTED : create — pay-later (shipper)

    PAYMENT_PENDING --> REQUESTED : payment_captured (system · webhook)
    PAYMENT_PENDING --> EXPIRED : payment_timeout (system · cron)
    PAYMENT_PENDING --> CANCELLED : cancel (shipper)

    REQUESTED --> ACCEPTED : accept (driver)
    REQUESTED --> REJECTED : reject (driver)
    REQUESTED --> EXPIRED : request_timeout (system · cron)
    REQUESTED --> CANCELLED : cancel (shipper)

    ACCEPTED --> PICKED_UP : pickup (driver · OTP)
    ACCEPTED --> BOUNCED : trip_departed (system · trip departed)
    ACCEPTED --> CANCELLED : cancel (driver or shipper)
    ACCEPTED --> CANCELLED : payment_overdue (system · cron)

    PICKED_UP --> DELIVERED : deliver (driver · OTP)

    REJECTED --> [*]
    EXPIRED --> [*]
    CANCELLED --> [*]
    BOUNCED --> [*]
    DELIVERED --> [*]
```

### Trip State Machine

```mermaid
stateDiagram-v2
    direction LR

    [*] --> OPEN : create (driver)
    OPEN --> IN_TRANSIT : depart (driver)
    IN_TRANSIT --> COMPLETED : complete (driver)
    OPEN --> CANCELLED : cancel (driver)
    IN_TRANSIT --> CANCELLED : cancel (driver)

    COMPLETED --> [*]
    CANCELLED --> [*]
```

---

## 3. Pickup / Delivery OTP & Redis Tracking

- `TransitOrder.pickup_otp` and `TransitOrder.delivery_otp` store order-UUID-salted HMAC-SHA256 digests (`max_length=128`), generated and verified via `core.services.otp.get_send_otp_service()` hooks on `TransitOrder.objects`:
  - `TransitOrder.objects.create_pickup_otp(order, otp_code=None, commit=True) -> str`
  - `TransitOrder.objects.validate_pickup_otp(order, otp_code) -> bool`
  - `TransitOrder.objects.create_delivery_otp(order, otp_code=None, commit=True) -> str`
  - `TransitOrder.objects.validate_delivery_otp(order, otp_code) -> bool`
- Failed OTP verification attempts are tracked in Redis (`get_send_otp_service().cache_key(..., suffix="attempts")`) against `app_settings.MAX_OTP_ATTEMPTS` (default `5`) with TTL `OTP_ATTEMPT_WINDOW_SECONDS` (`86400`), addressing [Core Issue #37](https://github.com/singhjot85/core-common-django-apps/issues/37).

---

## 4. API Endpoints (`/api/transit/v1/`), Sweeps & Admin

- **DRF ViewSets** (`apps/transit/api/`): Router-backed `TransitTripViewSet`, `TransitOrderViewSet`, `TransitVehicleViewSet`, `TransitAddressViewSet`, and `CargoCategoryViewSet`. Shippers can search saved addresses (`GET addresses/fuzzy-search/?q=`, at most 20 matches), list active cargo categories, find open trips with available weight and endpoints within 10 km of the selected addresses (`GET trips/`), and read a saved route as GeoJSON (`GET trips/{id}/route/`). Trip discovery validates origin, destination, weight, optional cargo category, and hazardous cargo filters; results are ordered by departure time and ID and paginated at 50 per page (`page`, `page_size`, maximum 100). The route's line and endpoint markers are serialized with `django-rest-framework-gis` into a three-feature collection. Address create/retrieve responses retain their latitude and longitude fields for the booking client. Mutating trip/order endpoints require an `Idempotency-Key` header and delegate to `TripService` / `OrderService`. Cargo selection is an optional trip filter and is not part of the order creation payload yet.
- **Address suggestions**: The tenant address endpoint remains available without a geocoder. The optional `compose.photon.yml` service supplies Indian place suggestions through Nginx `/photon/` without a host port. Constance `TRANSIT_ENABLE_PUBLIC_PHOTON`, off by default, selects the public endpoint configured by `TRANSIT_PUBLIC_PHOTON_URL`; the backend sends the chosen URL to the booking page. Django makes no provider request.
- **Celery Sweeps** (`apps/transit/tasks.py`): `sweep_payment_timeouts_task`, `sweep_request_timeouts_task`, and `sweep_payment_overdue_task` use Redis singleton locking (`cache.add`) and `select_for_update(skip_locked=True)`, scheduled via `apps/transit/fixtures/periodic_task/*.json` (`TenantDatabaseScheduler`).
- **CargoCategory Fixture Seeder**: Loaded from `backend/apps/transit/fixtures/cargo_categories/categories.json` via `CargoCategoryFixtureSeeder` (`is_fixture = True`).
- **Django Admin** (`private_admin_site`): `TransitTrip`, `TransitOrder`, `TransitCargo`, `CargoDocument`, `OrderStatusEvent`, `TripStatusEvent`, and `IdempotencyKey` are read-only with `fieldsets` and `inlines`, plus service-backed actions (`cancel_selected_trips`, `expire_selected_orders`, `cancel_selected_orders`). `CargoCategory`, `OrderReview`, `Vehicle`, and unreferenced `TransitAddress` remain writeable.
