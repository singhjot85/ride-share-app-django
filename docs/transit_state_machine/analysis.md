# Transit State Machines & Services — Phase 1 Analysis

**Feature:** Order & Trip State Machines, FSM Executor, Services & Redis OTP Migration (Issue #223, Parent #204)
**Core Dependency:** `core-common-django-apps` `f64fc16` (`core.services.otp` / `core.services.otp_lockout`)
**Status:** Phase 1 — Analysis (Awaiting Approval)

---

## 1. Scope & Additional Tasks

1. **Core Submodule Bump & Redis OTP Migration (`# TODO(core#37)`)**:
   - Core `f64fc16` removed `core.apps.users.services.otp.base.BaseOTPService` and extracted `core.services.otp.OTPService` (`get_otp_service()`) and `core.services.otp_lockout.OTPLockoutService` (`get_otp_lockout_service()`).
   - Migrate `apps/transit/managers.py` off the removed `core.apps.users.services.otp.base` import to `core.services.otp.OTPService` / `core.services.otp_lockout`.
   - Move `otp_attempts` from PostgreSQL (`TransitOrder.otp_attempts`) to Redis cache keys (`schema:transit_delivery_otp_attempts:<order_id>`, `schema:transit_pickup_otp_attempts:<order_id>`), removing the `DirtyFieldsMixin` DB counter guard from `AbstractTransitOrder`.
2. **`models_abstract/` Split**:
   - Respect and document the split of `backend/apps/transit/models_abstract.py` into `backend/apps/transit/models_abstract/` (`transit_address.py`, `transit_cargo.py`, `transit_order.py`, `transit_trip.py`, `transit_vehicle.py`, `__init__.py`), and remove the obsolete `models_abstract.py` file.
3. **Transit FSM & Service Layer (Issue #223)**:
   - Declarative **Order** and **Trip** transition tables executed by one shared `FSMExecutor` (the sole code allowed to mutate `status`).
   - `OrderService`, `TripService`, `PaymentService.on_webhook` owning `transaction.atomic()`, `select_for_update()` lock ordering (`trip` first -> `orders` ordered by `id`), and trip-to-order cascades.
   - `OrderReview`, `TripStatusEvent`, `IdempotencyKey` models + `TransitOrder` / `TransitTrip` schema updates.
   - Celery beat timeout sweeps (`skip_locked=True` + Redis singleton lock), `on_commit` notification/refund tasks, no-op penalty/payout hooks, Django admin actions, and DRF action endpoints requiring `Idempotency-Key`.

---

## 2. Input Source & Output Contract

- **Callers:**
  - **DRF API:** Driver (`accept`, `reject`, `cancel`, `pickup`, `deliver`, `publish`, `depart`, `complete`, `trip cancel`) and Booker (`create`, `cancel`), requiring `Idempotency-Key` header.
  - **Django Admin:**
  - Major models (`TransitOrder`, `TransitTrip`, `TransitCargo`, `CargoDocument`, `OrderStatusEvent`, `TripStatusEvent`, `IdempotencyKey`) are **read-only** in Django admin, organized with `fieldsets` and `inlines`, with `status` always read-only and admin actions calling `OrderService` / `TripService`.
  - Only admin-editable/triage models (`CargoCategory`, `OrderReview`, stub `Vehicle`, unreferenced `TransitAddress`) remain writeable.
- **Celery Beat:**
  - Implement sweep tasks (`sweep_payment_timeouts`, `sweep_request_timeouts`, `sweep_payment_overdue`) with `skip_locked=True` and Redis singleton lock, and leave a `# TODO(celery-beat)` note for wiring into `CELERY_BEAT_SCHEDULE` once Celery Beat is enabled.
  - **Celery Beat:** Sweeps for `payment_timeout`, `request_timeout`, `payment_overdue`.
  - **Razorpay Webhook:** `PaymentService.on_webhook`.
- **Output Contract:**
  - Consistent result dataclass (`TransitionResult(success, status, reason_code, data, replayed)`).
  - Failure reason codes: `invalid_source_state`, `wrong_actor`, `guard_failed:<name>`, `idempotent_replay`, `not_found`.
  - Replaying an `idempotency_key` + `command` returns the stored response (`response_status`, `response_body`).

---

## 3. Database Schema Changes

- **`TransitOrder`** (`transit_order.py`):
  - `OrderStatus`: `payment_pending`, `requested`, `accepted`, `picked_up`, `delivered`, `rejected`, `expired`, `cancelled`, `bounced`.
  - Add `payment_timing` (`pay_at_request`, `pay_after_accept`), `payment_expires_at`, `request_expires_at`, `payment_due_at`, `picked_up_at`, `delivered_at`, `cancelled_by` (`shipper`, `driver`, `system`).
  - Rename/replace `hold_expires_at` with `request_expires_at` (check constraint: `status = 'requested'` -> `request_expires_at IS NOT NULL`).
  - Add `pickup_otp` (`CharField(128, blank=True, default="")`) alongside `delivery_otp` (`CharField(128, blank=True, default="")`).
  - Remove `otp_attempts` (moved to Redis) and remove `needs_ops_review`, `reviewed_by`, `reviewed_at` (moved to `OrderReview`).
  - Add cron sweep indexes: `(status, request_expires_at)`, `(status, payment_expires_at)`, `(status, payment_due_at)`.
- **`TransitTrip`** (`transit_trip.py`):
  - `TripStatus`: `open`, `in_transit`, `completed`, `cancelled` (replacing `draft`/`published` with `open` per §5.1).
  - Existing DB constraints (`0 <= remaining_weight_kg <= total_weight_kg`, `origin != destination`) retained.
- **`OrderReview`** (new model in `transit_order.py`):
  - `order` (`ForeignKey(TRANSIT_ORDER_MODEL, CASCADE, related_name="reviews")`), `reason` (`bounced` / `other_category`), `status` (`pending` / `cleared` / `rejected`), `reviewer` (`CRM_CUSTOMER_MODEL`, `SET_NULL`, nullable), `notes` (`TextField(blank=True)`), `reviewed_at` (`DateTimeField(null=True, blank=True)`).
- **`OrderStatusEvent`** (`transit_order.py`):
  - Add `event` (`CharField(32)`), `actor_type` (`shipper` / `driver` / `system`), `caused_by` (`ForeignKey(TRANSIT_TRIP_STATUS_EVENT_MODEL, SET_NULL, null=True, blank=True)`).
- **`TripStatusEvent`** (new append-only model in `transit_trip.py`):
  - `trip` (`ForeignKey`), `from_status`, `to_status`, `event`, `actor` (`CRM_CUSTOMER_MODEL`, `SET_NULL`, nullable), `actor_type`, `reason`, `created` (append-only `save`/`delete` guard).
- **`IdempotencyKey`** (new model):
  - `key` (`CharField(64)`), `command` (`CharField(64)`), `response_status` (`PositiveSmallIntegerField`), `response_body` (`JSONField`), unique `(key, command)`.
- **Model `save()` guard**:
  - `TransitOrder` and `TransitTrip` reject direct `status` writes unless executed inside an active `FSMExecutor` context (`contextvars.ContextVar` token).

---

## 4. Caching, Async & Query Performance

- **Caching (Redis):**
  - OTP attempt tracking & lockout via `core.services.otp.OTPService` / `OTPLockoutService` (`schema:transit_pickup_otp_attempts:<order_id>`, `schema:transit_delivery_otp_attempts:<order_id>`).
  - Celery Beat singleton lock via `cache.add(lock_key, "1", timeout=...)`.
  - Webhook dedupe cache key alongside DB `IdempotencyKey`.
- **Query Performance:**
  - Services always acquire `select_for_update()` in strict order: `TransitTrip` first, then `TransitOrder` rows sorted by `id`.
  - Cron sweeps query indexed `(status, *_expires_at / payment_due_at)` with `select_for_update(skip_locked=True)`.
- **Async / Celery:**
  - Notifications and refund tasks queued strictly via `queue_task(..., on_commit=True)`.
  - Hook registry (`on_cancel_penalty`, `on_bounce_penalty`, `on_delivered`) invokes no-op POC stubs post-commit.

---

## 5. Open Points for Discussion

| # | Question | Recommendation |
|---|---|---|
| 1 | **`payment_timing` default source (§15.1)** | Add `DEFAULT_PAYMENT_TIMING` in `apps.transit.app_settings` (defaulting to `"pay_after_accept"`), overridable per `TransitOrder` at creation if allowed by settings. |
| 2 | **Timeout defaults (§15.2)** | Add `PAYMENT_EXPIRY_SECONDS` (900s / 15 min), `REQUEST_EXPIRY_SECONDS` (7200s / 2 hours), and `PAYMENT_DUE_SECONDS` (3600s / 1 hour) in `apps.transit.app_settings` (`Settings`/`Constance`). |
| 3 | **`TripStatus` `open` vs `draft`/`published`** | Update `TripStatus` to `open`, `in_transit`, `completed`, `cancelled` as specified in Issue #223 §5 & §9 (since we are early POC, update `0001_initial` or add clean migration `0002` — recommend clean `0002` migration if DB already migrated). |
| 4 | **`TransitOrder.hold_expires_at` -> `request_expires_at`** | Rename `hold_expires_at` to `request_expires_at` and add `payment_expires_at` and `payment_due_at` per Issue #223 §9. |
| 5 | **DB `otp_attempts` removal** | Drop `otp_attempts` column from `TransitOrder` and remove `DirtyFieldsMixin` OTP check, delegating attempt counting/lockout to Redis via `core.services.otp_lockout` / `OTPService`. |

---

## 6. Proposed Implementation Phases (1 Commit per Phase)

1. **Core Bump, `models_abstract/` Cleanup & Redis OTP** — Commit core submodule bump + `models_abstract/` split + remove `models_abstract.py` + migrate `TransitOrderManager` to `core.services.otp` & Redis attempts.
2. **Schema Updates & Migrations** — Add `OrderReview`, `TripStatusEvent`, `IdempotencyKey`, updated `TransitOrder` / `TransitTrip` / `OrderStatusEvent` fields, `save()` status guard, constraints, indexes, and migration `0002`.
3. **FSM Core & Transition Tables** — Implement `Transition` dataclass, `FSMExecutor` (10-step pipeline), group rules, hooks registry, `Order` and `Trip` transition tables.
4. **Services & Cascades** — Implement `OrderService`, `TripService`, `PaymentService.on_webhook` with lock ordering and `on_commit` task wiring.
5. **Celery Sweeps, Admin Actions & DRF Endpoints** — Implement beat tasks (`skip_locked`, Redis lock), notification/refund stubs, admin actions, and DRF endpoints requiring `Idempotency-Key`.
6. **Tests & Documentation** — Unit tests for every transition row & group rule, integration tests (cascades, late webhook, replay), `TransactionTestCase` concurrency tests, and `Readme.md` updates.
