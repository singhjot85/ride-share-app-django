---
slug: routing-service
tier: M
status: approved
date: 2026-12-23
approved-by: user
---
# routing-service — Analysis

## Goal
Add an append-only `TransitRoute` PostGIS route cache and a `RoutingService` that serves cached, direction-matched, sub-path-sliced routes between any two points (falling back to OpenRouteService `driving-hgv` on cache miss), exposed to drivers via a route-suggestion endpoint and wired into `POST /api/transit/v1/trips/` via an optional `route_id`.

## Decisions
- D1: Keep `TransitRoute` in `apps.transit` (tenant-scoped, append-only) — matches `TransitTrip`/`TransitAddress` and avoids introducing a new public app for the POC.
- D2: Match cached non-expired `TransitRoute` rows using a configurable radius (`ROUTE_MATCH_RADIUS_M`, default `500` m), directional check `ST_LineLocatePoint(path, origin) < ST_LineLocatePoint(path, destination)`, and slice the returned geometry with `ST_LineSubstring` so a request for `B -> C` on a cached `A -> B -> C -> D` route returns only `B -> C`.
- D3: Call OpenRouteService (`driving-hgv`) only on cache miss (zero non-expired directional matches). Persist each returned ORS route as an append-only `TransitRoute` row and return it as a recommendation to the driver.
- D4: Add optional `route_id` to `TripCreateSerializer`. When provided on `POST /api/transit/v1/trips/`, the server fetches the `TransitRoute`, validates it matches `origin -> destination`, slices the required segment, and saves it on `TransitTrip.path`. Existing callers omitting `route_id` remain unaffected.
- D5: Set `TransitRoute.expires_on` from `app_settings.EXPIRE_ROUTE_AFTER_SECONDS` (default `2592000` s / 30 days), matching the existing `*_SECONDS` naming convention in `TransitSettings`.
- D6: Core boundary workaround (Route C) tracked in `singhjot85/core-common-django-apps#81` (`LazyDynamicChoices` for `Integration.integration_key` / `CredentialsManager.name`, `get_credentials()` hook, and `EncryptedJSONField`). Until core merges and bumps, `OpenRouteServiceBackend` reads `app_settings.ORS_API_KEY`.

## Concerns
| Concern | Plan |
| --- | --- |
| **Tenancy** | `TransitRoute` lives in `apps.transit` (`DJANGO_TENANT_PRIVATE_APPS`), scoped to the active tenant schema via `available_objects`. |
| **Data & migrations** | New `TransitRoute` model in `db_migrations/transit/` with `PointField`/`LineStringField` (`geography=True, srid=4326`), GiST index on `path`, composite index on `(expires_on, profile)`, and `chk_route_dist_pos` check constraint. Take `make db-dump` before running migrations. |
| **Failure policy** | Missing `ORS_API_KEY`, ORS HTTP/timeout errors, invalid GeoJSON, or mismatched/expired `route_id` fail fast with explicit exceptions (`RoutingConfigurationError`, `RoutingProviderError`, `RouteNotFoundError`, `RouteMismatchError`). API translates configuration/provider failures to `502`/`503` and invalid `route_id`/mismatch to `400`/`404`. |
| **Permissions** | Route suggestion endpoint (`POST /api/transit/v1/routes/suggest/`) requires `IsAuthenticatedDriver`. |
| **Logging & PII** | Log provider call latency, profile, route count, and error status without logging `ORS_API_KEY` or full request headers. |
| **Compatibility & settings** | Swappable model key `TRANSIT_ROUTE_MODEL = "transit.TransitRoute"` in `base_models.py` and getter `get_transit_route_model()` in `apps.transit`. New `TransitSettings` keys: `EXPIRE_ROUTE_AFTER_SECONDS`, `ROUTE_MATCH_RADIUS_M`, `ORS_API_KEY`, `ORS_BASE_URL`, `ORS_PROFILE`, `ORS_TIMEOUT_SECONDS`. |

## Not doing
- Redis caching layer (PostGIS `TransitRoute` is the POC cache; Redis is deferred per `routing-n-maps.md`).
- Turn-by-turn navigation, rerouting, or waypoints UI on Android.
- Making `route_id` mandatory on `POST /api/transit/v1/trips/` (kept optional to preserve existing tests and callers).
- Periodic cleanup/purge task for expired `TransitRoute` rows (rows remain append-only; expired rows are simply filtered out by `expires_on__gt=now`).
