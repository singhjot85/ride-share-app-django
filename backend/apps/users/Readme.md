# Users Application (`apps.users`)

The host-level `users` application extends the core framework authentication system with rideshare-specific identity attributes, role flags, and permission guards.

---

## 1. Architecture & Model Hierarchy

This app swaps the default `AUTH_USER_MODEL` (`core.apps.users.models.User`) while inheriting core's underlying domain logic directly:

```
apps.users.models.User
 └── core.apps.users.models_abstract.AbstractUser
      ├── django.contrib.auth.models.AbstractUser
      └── core.utils.models.BaseUserModel (UUID PK, timestamps, soft-delete, phone attributes)
```

### Models

| Model | Inherits From | Key Attributes & Responsibilities |
|---|---|---|
| `User` | `core_abstract.AbstractUser` | Swappable `AUTH_USER_MODEL`. Adds `is_driver` and `is_shipper` role flags. |
| `SocialAccount` | `core_abstract.AbstractSocialAccount` | Swappable `USERS_SOCIAL_ACCOUNT_MODEL`. Links OAuth2 identity providers. |
| `OTPLog` | `core_abstract.AbstractOTPLog` | Swappable `USERS_OTP_LOG_MODEL`. Delivery lifecycle audit trail for SMS/email OTPs. |

---

## 2. Dynamic Model Getters

Always use the model getter functions exported from `apps.users` (or `core.apps.users`):

```python
from apps.users import get_user_model, get_social_account_model, get_otp_log_model

User = get_user_model()
SocialAccount = get_social_account_model()
OTPLog = get_otp_log_model()
```

---

## 3. Role Flags & Permissions

### Model Flags

- `is_driver` (`bool`, default: `False`): Designates whether the user is a registered vehicle driver.
- `is_shipper` (`bool`, default: `False`): Designates whether the user is a parcel shipper/sender.

### DRF Permissions (`apps.users.permissions`)

- **`IsAuthenticatedDriver`**:
  Enforces `request.user.is_authenticated and request.user.is_active and request.user.is_driver`.
- **`IsAuthenticatedShipper`**:
  Enforces `request.user.is_authenticated and request.user.is_active and request.user.is_shipper`.

Usage in DRF viewsets:

```python
from rest_framework.viewsets import ModelViewSet
from apps.users.permissions import IsAuthenticatedDriver, IsAuthenticatedShipper

class DriverRouteViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedDriver]
    ...

class ParcelBookingViewSet(ModelViewSet):
    permission_classes = [IsAuthenticatedShipper]
    ...
```

## Authenticated booking page

`/book/` renders the Book Delivery interface from `book_view.jinja`, which includes separate Route, Cargo, Trips, and Summary templates. The summary stacks the starting point and ending point with a centered circled direction icon. The Route step shows a locked basemap with the browser's current location as a provisional starting marker when permission is granted. **Select on map** unlocks the map without requiring an address suggestion; a click opens editable address confirmation and saves that exact point through the Transit address API. Nearby saved-address details can prefill the form, while manual entry works when suggestions fail. **Use current location** opens the same confirmation flow. The new address is used for nearby trip search and booking. The Cargo step loads optional cargo categories, requires parcel weight, and prefills editable recipient fields from the current customer. The Trips step lists matching open trips and loads a selected trip's saved GeoJSON route in MapLibre. Cargo choices filter trips but are not saved with the order yet. The browser loads the public OpenFreeMap basemap directly; text summaries remain visible if tiles fail. Set `MAP_STYLE_URL` to override the public style URL for local or POC deployments. The pinned MapLibre JS and CSS are served from host static assets.

Template labels resolve from the bilingual `backend/labels/users_template_label.json` configured by `TEMPLATE_LABELS_FILES`. Separate `en.json` and `hi.json` copies are not used by the app.

Booking page copy is kept in `backend/labels/book_template_label.json`. `BookView.template_label_interface_type` loads it into `labels` for the Route, Cargo, and Trips templates. The template passes the label map to `book.js`, which selects the active language for dynamic messages; the shared layout resolves its brand label separately.

Address suggestions show tenant-saved addresses first. The browser then queries the configured Photon URL for Indian places after three characters. Start the optional local instance with `make additional-services`; its first start downloads the India index. The Make target accepts `ADDITIONAL_COMPOSE_FILES` and `ADDITIONAL_SERVICES` so future routing services can be launched from their own Compose files. Nginx serves `/photon/` and proxies requests to the container over the Compose network; Photon has no host port. The backend sends only one URL to the booking page. The Transit Constance flag `TRANSIT_ENABLE_PUBLIC_PHOTON`, off by default, selects `TRANSIT_PUBLIC_PHOTON_URL` instead of Django's `LOCAL_PHOTON_URL`. The local URL defaults to `/photon/`, and the public URL defaults to `https://photon.komoot.io`. Selecting a provider place opens editable address fields; confirmation saves it through the Transit address API. Provider errors leave saved-address search available.

`OrderService.js` maps the frontend to `/api/transit/v1/`:

| Frontend methods | API endpoints | Backend |
|---|---|---|
| `searchAddresses`, `getAddress`, `createAddress` | `addresses/fuzzy-search/`, `addresses/{id}/`, `addresses/` | `TransitAddressViewSet` |
| `listCargoCategories` | `cargo-categories/` | `CargoCategoryViewSet` |
| `findTrips`, `getTripRoute` | `trips/`, `trips/{id}/route/` | `TransitTripViewSet` |
| `createOrder`, `cancelOrder`, `reviewOrder`, `completeOrderStep` | `orders/`, `orders/{id}/cancel|accept|reject|pickup|deliver/` | `TransitOrderViewSet` |
| `createTrip`, `transitionTrip` | `trips/`, `trips/{id}/depart|complete|cancel/` | `TransitTripViewSet` |
| `listVehicles`, `getVehicle`, `createVehicle` | `vehicles/`, `vehicles/{id}/` | `TransitVehicleViewSet` |
