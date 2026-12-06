# Transit Seeders, Views & Admin Map Tiles — Phase 1/2 Analysis

## Approved Plan
1. **Dev Seeders (`setup/`):**
   - `backend/setup/users/dev_users/users.json` & `backend/setup/users/seeders.py`: Add `is_booker` and `is_driver` flags to dev users and subclass `DevUserSeeder` in host `setup/users/seeders.py` to include `"is_booker"` and `"is_driver"` in `method.default_fields`.
   - `backend/setup/transit/`: Add `DevTransitAddressSeeder` (`TransitAddress`) and `DevVehicleSeeder` (`Vehicle`, linking `owner` via `$ref` to `driver_rajesh`) with sample JSON data, exported in `backend/setup/transit/seeder.py`.
2. **Transit API Views (`apps/transit/api/views.py`, `serializers.py`):**
   - `TransitVehicleViewSet`: `RetrieveModelMixin`, `ListModelMixin`, `create`, explicit `VehicleSerializer` (`fields`, `read_only_fields`), `get_queryset()` scoped to `owner=self._get_customer(request)` (or all if `request.user.is_staff`), `list()` defaulting to caller's customer and allowing `?customer=<uuid>` only if it matches caller or `request.user.is_staff`.
   - `TransitTripViewSet`: Remove `location` / `get_or_create_location` stub.
   - `TransitAddressViewSet`: `RetrieveModelMixin` (`get`), `create`, explicit `TransitAddressSerializer` (`fields`, `read_only_fields`), and `@action(detail=False, methods=["get"], url_path="fuzzy-search")` stub with `# TODO` (paired with a `core-common-django-apps` issue for a generic fuzzy search adapter).
3. **Admin Map Tiles (`apps/transit/admin.py`):**
   - Add a shared `CartoOSMWidget(gis_forms.OSMWidget)` pointing OpenLayers `ol.source.XYZ` at `https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png` on `TransitAddressAdmin` and `TransitTripAdmin`.
