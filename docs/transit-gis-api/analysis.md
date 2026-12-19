# Transit GIS API

- Input: saved `TransitTrip.path` and `TransitAddress.point`, plus validated trip search query parameters.
- Output: the existing route, origin, and destination GeoJSON features; a paginated trip discovery list. Address create/retrieve keeps latitude and longitude for the booking client.
- Reuse: `GeoFeatureModelSerializer` generates geometry and the collection envelope. Existing `TripSearchSerializer` and PostGIS distance queries enforce search filters.
- Database: no schema or data mutation. The trip query retains its related-object joins and adds stable ordering before pagination. No backup or migration is needed.
- Caching, async, cron, retries, logging, tenancy: unchanged. Queries continue to use the request's tenant schema. No new side effects or failure modes beyond DRF page validation.
- Data and settings: no fixture, seed, or new app setting. The GIS package is a host dependency.
- Documentation: update `apps/transit/Readme.md` for the paginated contract and GIS serialization.
- Other transit surfaces: address API uses scalar latitude and longitude by contract; fuzzy suggestions are capped at 20, cargo categories form a bounded catalogue, and vehicles are scoped to one owner. None currently needs a new GeoJSON endpoint or pagination.
