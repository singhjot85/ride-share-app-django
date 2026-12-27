---
kind: app
status: verified
verified-against: 066c8e1 2026-12-24
---
# Transit Application (`apps.transit`)

## Purpose
Domain data models, Order & Trip finite-state machines, transactional services, Redis-backed OTP validation, PostGIS route caching (`TransitRoute` / `RoutingService`), DRF ViewSets, Celery timeout sweeps, fixture seeders, and Django Admin configuration for LoadShare's route-based parcel logistics. All models live in the tenant schema (`DJANGO_TENANT_PRIVATE_APPS`). It deliberately excludes turn-by-turn navigation, escrow/payouts, and cross-tenant route sharing.

## Data Model (ER)
All concrete models subclass abstract bases under `apps/transit/models_abstract/` and inherit `core.utils.models.BaseModel` (UUID `id`, `created`, `modified`, `is_removed`, `removed_by`). Access them only via getters exported from `apps.transit`.

| Model | Swappable Key | Schema | Role |
| --- | --- | --- | --- |
| `AbstractTransitAddress` | `TRANSIT_ADDRESS_MODEL` | tenant | Immutable address with PostGIS `PointField(geography=True, srid=4326)` and GiST index |
| `AbstractCargoCategory` | `TRANSIT_CARGO_CATEGORY_MODEL` | tenant | Admin-editable goods catalogue seeded by `CargoCategoryFixtureSeeder` |
| `AbstractVehicle` | `TRANSIT_VEHICLE_MODEL` | tenant | Minimal stub model unblocking `TransitTrip.vehicle` FK |
| `AbstractTransitRoute` | `TRANSIT_ROUTE_MODEL` | tenant | Append-only PostGIS route cache implementing `RouteCacheModelMixin` |
| `AbstractRouteProviderLog` | `TRANSIT_ROUTE_PROVIDER_LOG_MODEL` | tenant | Append-only `BaseLogModel` recording outbound routing provider requests/responses |
| `AbstractTransitTrip` | `TRANSIT_TRIP_MODEL` | tenant | Driver-published route (`open`, `in_transit`, `completed`, `cancelled`) with capacity and status-write guard |
| `AbstractTransitOrder` | `TRANSIT_ORDER_MODEL` | tenant | Parcel booking across 9 states with OTP digests and sweep indexes |
| `AbstractTransitCargo` | `TRANSIT_CARGO_MODEL` | tenant | Order line items enforcing category exclusions and review triggers |
| `AbstractCargoDocument` | `TRANSIT_CARGO_DOCUMENT_MODEL` | tenant | Tenant-scoped shipping/KYC file uploads |
| `AbstractOrderReview` | `TRANSIT_ORDER_REVIEW_MODEL` | tenant | Operations triage queue (`bounced` / `other_category`) |
| `AbstractOrderStatusEvent` | `TRANSIT_ORDER_STATUS_EVENT_MODEL` | tenant | Append-only audit log of order status transitions |
| `AbstractTripStatusEvent` | `TRANSIT_TRIP_STATUS_EVENT_MODEL` | tenant | Append-only audit log of trip status transitions |
| `AbstractIdempotencyKey` | `TRANSIT_IDEMPOTENCY_KEY_MODEL` | tenant | Stored `(key, command)` response cache for replay |

```mermaid
erDiagram
    TRANSIT_ADDRESS ||--o{ TRANSIT_TRIP : origin_or_dest
    VEHICLE ||--o{ TRANSIT_TRIP : assigned
    TRANSIT_TRIP ||--o{ TRANSIT_ORDER : carries
    TRANSIT_TRIP ||--o{ TRIP_STATUS_EVENT : logs
    TRANSIT_ORDER ||--o{ TRANSIT_CARGO : contains
    TRANSIT_ORDER ||--o{ CARGO_DOCUMENT : attaches
    TRANSIT_ORDER ||--o{ ORDER_REVIEW : flags
    TRANSIT_ORDER ||--o{ ORDER_STATUS_EVENT : logs
    TRIP_STATUS_EVENT ||--o{ ORDER_STATUS_EVENT : causes
    CARGO_CATEGORY ||--o{ TRANSIT_CARGO : classifies
    CARGO_CATEGORY }o--o{ TRANSIT_TRIP : excludes
    TRANSIT_ROUTE {
        uuid id PK
        point origin
        point destination
        linestring path
        int distance_m
        int duration_s
        string provider
        string profile
        datetime expires_on
    }
```

## State Machine (FSM)
- Direct `status` mutation on `TransitTrip` and `TransitOrder` is blocked outside `fsm_execution_context()`.
- Transitions are defined declaratively in `apps/transit/fsm/tables.py` (`ORDER_TRANSITIONS`, `TRIP_TRANSITIONS`) and executed by `FSMExecutor` under strict lock order (`TransitTrip` -> `TransitOrder` ordered by `id`).

```mermaid
stateDiagram-v2
    direction TB
    [*] --> PAYMENT_PENDING : create (pay-first)
    [*] --> REQUESTED : create (pay-later)
    PAYMENT_PENDING --> REQUESTED : payment_captured
    PAYMENT_PENDING --> EXPIRED : payment_timeout
    PAYMENT_PENDING --> CANCELLED : cancel
    REQUESTED --> ACCEPTED : accept
    REQUESTED --> REJECTED : reject
    REQUESTED --> EXPIRED : request_timeout
    REQUESTED --> CANCELLED : cancel
    ACCEPTED --> PICKED_UP : pickup (OTP)
    ACCEPTED --> BOUNCED : trip_departed
    ACCEPTED --> CANCELLED : cancel / payment_overdue
    PICKED_UP --> DELIVERED : deliver (OTP)
```

```mermaid
stateDiagram-v2
    direction LR
    [*] --> OPEN : create
    OPEN --> IN_TRANSIT : depart
    IN_TRANSIT --> COMPLETED : complete
    OPEN --> CANCELLED : cancel
    IN_TRANSIT --> CANCELLED : cancel
```

## Flows

### Route Suggestion & Sub-Path Slicing
```mermaid
flowchart LR
    Driver["POST /routes/suggest/"] --> Cache{"Cached, non-expired, directional route?"}
    Cache -->|Hit| Slice["ST_LineSubstring slice (cache)"]
    Cache -->|Miss| ORS["POST OpenRouteService driving-hgv"]
    ORS --> Store["Save append-only TransitRoute"]
    Store --> Resp["Return RouteSuggestion list (ors)"]
    Slice --> Resp
    Resp --> Publish["POST /trips/ with route_id"]
    Publish --> TripSlice["Slice path and save TransitTrip.path"]
```

### Order & Trip Execution
```mermaid
flowchart LR
    Caller["API / Admin / Cron / Webhook"] --> Svc["OrderService / TripService / PaymentService"]
    Svc --> Exec["FSMExecutor"]
    Exec --> DB[("Postgres: status + event")]
    Exec --> Celery["queue_task(on_commit=True)"]
```

## Public Interface
| Surface | Signature / Path | Notes |
| --- | --- | --- |
| Getter | `get_transit_route_model()`, `get_route_provider_log_model()` | Exported from `apps.transit` (plus existing model getters) |
| Service | `RoutingService.suggest_routes(route_model, origin, destination, ...)` | Decoupled `BaseService` subclass; returns cached sliced routes or fetches/stores via backend and queues `RouteProviderLog` |
| Service | `RoutingService.slice_route_for_trip(route_model, route_id, origin, destination, ...)` | Validates non-expired directional match and returns sliced `LineString` |
| Registry | `openroute_parser_registry` | `ClassRegistry` mapping routing profiles (e.g. `driving-hgv`) to parser classes |
| Expressions | `apps.transit.database.expressions` | `LineLocatePoint`, `LineSubstring`, `LengthGeography` PostGIS expressions |
| Endpoint | `POST /api/transit/v1/routes/suggest/` | `IsAuthenticatedDriver`; body `origin_id`, `destination_id` (`200` hit, `202` async miss) |
| Endpoint | `POST /api/transit/v1/routes/suggest-by-coordinates/` | `IsAuthenticatedDriver`; raw `origin` / `destination` lat/lng pairs (`200` hit, `202` async miss) |
| Endpoint | `GET /api/transit/v1/routes/suggest/{job_id}/` | `IsAuthenticatedDriver`; polls async route-suggestion job (`pending` / `ready` / `failed`) |
| Endpoint | `POST /api/transit/v1/trips/` | `IsAuthenticatedDriver`; required `route_id` populates sliced `TransitTrip.path` |
| Endpoint | `GET /api/transit/v1/trips/` & `GET trips/{id}/route/` | `IsAuthenticatedShipper`; trip discovery matches pickup/destination within 10 km of the trip path corridor in route order, and returns GeoJSON route |
| Endpoint | `/api/transit/v1/orders/`, `/vehicles/`, `/addresses/`, `/cargo-categories/` | Existing ViewSets; mutating trip/order endpoints require `Idempotency-Key` |
| Endpoint | `GET /api/transit/v1/addresses/fuzzy-search/` | `IsAuthenticated`; saved-address matches plus server-side Photon suggestions (`local_only=1` skips Photon) |
| Tasks | `sweep_payment_timeouts_task`, `sweep_request_timeouts_task`, `sweep_payment_overdue_task`, `fetch_route_suggestions_task` | Redis-locked sweeps via `TenantDatabaseScheduler` and async ORS fetch task |

## Settings
| Key | Descriptor | Type | Default | Description |
| --- | --- | --- | --- | --- |
| `EXPIRE_ROUTE_AFTER_SECONDS` | `Constance` | `int` | `2592000` | TTL (seconds, 30 days) for `TransitRoute.expires_on` |
| `ROUTE_MATCH_RADIUS_M` | `Constance` | `int` | `500` | Max distance (meters) from a cached route line for sub-path matching |
| `FULL_START_TOLERANCE` | `Constance` | `float` | `0.01` | Fraction threshold below which a match is treated as starting at the origin |
| `FULL_END_TOLERANCE` | `Constance` | `float` | `0.99` | Fraction threshold above which a match is treated as ending at the destination |
| `ROUTE_JOB_TTL_SECONDS` | `Constance` | `int` | `300` | Redis TTL (seconds) for async route-suggestion job results |
| `ORS_BASE_URL` | `Constance` | `str` | `"https://api.heigit.org/openrouteservice"` | OpenRouteService API base URL |
| `ORS_PROFILE` | `Constance` | `str` | `"driving-hgv"` | Default OpenRouteService routing profile |
| `ORS_TIMEOUT_SECONDS` | `Constance` | `int` | `10` | HTTP timeout (seconds) for OpenRouteService requests |
| `ROUTING_BACKEND` | `Settings` | `str` | `apps.transit.services.routing_service.backends.openrouteservice.OpenRouteServiceBackend` | Dotted import path for the routing backend |
| `ROUTING_INTEGRATION_KEY` | `Settings` | `str` | `"openrouteservice"` | Integration key used to resolve active routing credentials |
| `ENABLE_PUBLIC_PHOTON` | `Constance` | `bool` | `False` | Use public Photon endpoint for address suggestions |
| `PUBLIC_PHOTON_URL` | `Constance` | `str` | `"https://photon.komoot.io"` | Public Photon base URL |
| `LOCAL_PHOTON_URL` | Django setting/env | `str` | `"/photon/"` | Browser-facing local Photon proxy path |
| `LOCAL_PHOTON_SERVER_URL` | Django setting/env | `str` | `""` | Server-side local Photon base URL (defaults to `http://photon:2322`) |
| `MAX_OTP_ATTEMPTS` | `Constance` | `int` | `5` | Max failed pickup/delivery OTP attempts per order |
| `OTP_ATTEMPT_WINDOW_SECONDS` | `Constance` | `int` | `86400` | Redis TTL for OTP failed-attempt counters |
| `DEFAULT_PAYMENT_TIMING` | `Constance` | `str` | `"pay_after_accept"` | Default order payment collection timing |
| `PAYMENT_EXPIRY_SECONDS` | `Constance` | `int` | `900` | Seconds before unpaid pay-at-request order expires |
| `REQUEST_EXPIRY_SECONDS` | `Constance` | `int` | `7200` | Seconds before unaccepted requested order expires |
| `PAYMENT_DUE_SECONDS` | `Constance` | `int` | `3600` | Seconds after acceptance before payment is overdue |
| `MAP_TILE_URL` | `Constance` | `str` | `"https://tile.openstreetmap.de/{z}/{x}/{y}.png"` | XYZ tile URL for GeoDjango admin map widgets |

## Gotchas
- `TransitRoute` is strictly append-only (`save()` rejects updates, `delete()` raises `ValidationError`), matching `OrderStatusEvent` and `TripStatusEvent`.
- PostGIS `ST_LineLocatePoint` and `ST_LineSubstring` require `geometry`, not `geography`; `RoutingService` casts `path` to `GeometryField(srid=4326)` for slicing while using `geography` `dwithin` and `ST_Length` for meter-accurate distances.
- Pickup/delivery OTP digests use order-UUID-salted HMAC-SHA256 with Redis attempt tracking (`Core Issue #37`).
- `django-admin` (`private_admin_site`): `TransitTrip`, `TransitOrder`, `TransitCargo`, `CargoDocument`, `OrderStatusEvent`, `TripStatusEvent`, and `IdempotencyKey` are read-only with service-backed actions.
