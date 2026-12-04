# Transit Application (`apps.transit`)

Domain data models, PostGIS spatial definitions, delivery OTP manager hooks, fixture seeders, and Django Admin configuration for LoadShare's route-based parcel logistics.

---

## 1. Models & Schema Overview

All concrete models subclass abstract bases organized under `apps/transit/models_abstract/` (`transit_address.py`, `transit_cargo.py`, `transit_order.py`, `transit_trip.py`, `transit_vehicle.py`, re-exported via `models_abstract/__init__.py`). They inherit `core.utils.models.BaseModel` (UUID primary key `id`, `created`, `modified`, `is_removed`, `removed_by`), declare `swappable` settings targets, and must be accessed via dynamic getters exported from `apps.transit`:

```python
from apps.transit import (
    get_cargo_category_model,
    get_cargo_document_model,
    get_customer_model,
    get_order_status_event_model,
    get_transit_address_model,
    get_transit_cargo_model,
    get_transit_order_model,
    get_transit_trip_model,
    get_vehicle_model,
)
```

All customer foreign keys target `settings.CRM_CUSTOMER_MODEL` (never a hardcoded `Customer` import).

| Model | Summary | Key Rules & Constraints |
|---|---|---|
| `TransitAddress` | Inherits `AbstractAddress` + PostGIS `PointField(geography=True, srid=4326)` with GiST index | Immutable once referenced; referenced FKs use `on_delete=PROTECT` |
| `CargoCategory` | Admin-editable goods catalogue seeded by fixture seeder | Behavior hangs off boolean flags (`is_hazardous`, `is_perishable`, `requires_description`, `requires_review`) |
| `Vehicle` | Minimal stub model unblocking `TransitTrip.vehicle` FK | Full `DriverProfile`/`Vehicle` KYC lives in a separate task |
| `TransitTrip` | Driver-published route with `LineStringField(geography=True)` | Check constraints: `0 <= remaining_weight_kg <= total_weight_kg`, `origin != destination` |
| `TransitOrder` | Parcel booking (`ForeignKey` to `TransitTrip`, many orders per trip) | Check constraints: `requested => hold_expires_at` not null, non-empty recipient snapshot, unique `(shipper, idempotency_key)` |
| `TransitCargo` | Order line items (`TextField` description) | Rejects short descriptions when `requires_description`; enforces `excluded_categories` & `allows_hazardous`; auto-flags `order.needs_ops_review` when `requires_review` |
| `CargoDocument` | Tenant-scoped shipping/KYC file uploads (`reference_number` max 20 chars) | Attached to order and optionally one cargo item; `uploaded_by` protected |
| `OrderStatusEvent` | Append-only audit log of order status transitions | Rejects updates and deletions in `save()` / `delete()` |

---

## 2. Delivery OTP & Attempt Tracking

- `TransitOrder.delivery_otp` stores an order-UUID-salted HMAC-SHA256 digest (`max_length=128`), generated and verified via `core.services.otp.OTPService` (`get_otp_service()`) hooks on `TransitOrder.objects`:
  - `TransitOrder.objects.create_delivery_otp(order, otp_code=None, commit=True) -> str`
  - `TransitOrder.objects.validate_delivery_otp(order, otp_code) -> bool`
- Failed OTP verification attempts are tracked in Redis (`OTPService.make_attempts_key`) against `app_settings.MAX_OTP_ATTEMPTS` (default `5`) with TTL `OTP_ATTEMPT_WINDOW_SECONDS` (`86400`), addressing [Core Issue #37](https://github.com/singhjot85/core-common-django-apps/issues/37).

---

## 3. CargoCategory Fixture Seeder

Production cargo categories live in `backend/apps/transit/fixtures/cargo_categories/categories.json` and are loaded via `CargoCategoryFixtureSeeder` (`is_fixture = True`, `GetorCreateObject` to preserve admin edits) registered on startup in `TransitConfig.ready()` and re-exported in `setup/transit/seeder.py`.

---

## 4. Django Admin

All 8 models are registered on `private_admin_site` (`backend/apps/transit/admin.py`):
- `TransitOrderAdmin` includes `OpsReviewQueueFilter` (`Pending`, `Cleared`, `Review Not Required`) and read-only `delivery_otp`.
- `TransitAddressAdmin` locks fields to read-only and blocks deletion once referenced.
- `OrderStatusEventAdmin` uses `ReadOnlyAdmin` with deletion disabled.
