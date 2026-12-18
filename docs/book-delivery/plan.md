# Booking address suggestions plan

## Current implementation

The tenant's Transit address API stores confirmed addresses and supplies the first suggestions. The optional `compose.photon.yml` file runs an India-only Photon instance with a persistent index volume. The backend sends the booking page one Photon URL: the local endpoint by default, or the Constance-configured public endpoint when `ENABLE_PUBLIC_PHOTON` is on. Provider places and directly selected map pins require editable address confirmation before a single Transit address-create request. Map selection remains available if suggestions fail. The India index downloads when the Photon Compose file first starts; ordinary Django setup does not start that service.

For local Photon, run `make additional-services` from the repository root. This target combines the base Compose file with `compose.photon.yml` and starts Photon; `ADDITIONAL_COMPOSE_FILES` and `ADDITIONAL_SERVICES` can later include a routing service from a separate YAML file. The browser calls the same-origin `/photon/` path on Nginx by default; Nginx proxies it to Photon on the Compose network. Photon publishes no host port. Django's `LOCAL_PHOTON_URL` defaults to `/photon/`; set it only if the proxy path differs. Set Constance `TRANSIT_ENABLE_PUBLIC_PHOTON=true` and, if needed, `TRANSIT_PUBLIC_PHOTON_URL` to try a public Photon endpoint instead. The saved-address search remains usable with neither Photon endpoint available.

## Goal and scope

Let a shipper search for real Indian addresses, confirm the precise pickup or drop-off pin, and use the saved coordinates for trip discovery and booking. Keep the existing saved-address search as the first source of suggestions. This is a local-testing and POC plan; it does not include a production geocoder deployment.

## Provider and request flow

- Use [Photon](https://github.com/komoot/photon) for search-as-you-type suggestions and reverse geocoding. Its [API](https://github.com/komoot/photon/blob/master/docs/api-v1.md) supports `countrycode=IN`, a location bias, a result limit, and GeoJSON coordinates.
- Use the [public Photon server](https://github.com/komoot/photon#demo-server) only for occasional local experiments. Its maintainers direct other use to a separate instance and provide no availability guarantee. Before broader POC use, point a configurable geocoder URL at an instance operated for this project or a provider whose terms allow autocomplete.
- The browser calls the local geocoder through the Nginx `/photon/` reverse proxy, or calls the configured public endpoint. Django handles saved addresses and trip search; it does not make a blocking provider call during an HTTP request. Do not use the [public Nominatim API](https://operations.osmfoundation.org/policies/nominatim/) for autocomplete.
- Send only the typed query and an optional coarse location bias. Do not send customer contact details to the geocoder. Show OpenStreetMap attribution where provider terms require it.

## Implementation steps

1. **Configure the provider.** Start the optional Photon Compose file or switch to a public endpoint through Constance. `LOCAL_PHOTON_URL` configures the local proxy path, and `TRANSIT_PUBLIC_PHOTON_URL` configures the public endpoint. Check response format against several Delhi–Jaipur addresses during manual UI validation.
2. **Add a geocoder adapter in the frontend service layer.** Request Photon `/api` with a trimmed query, `countrycode=IN`, `limit=5`, and optional `lat`/`lon` bias. Normalize each GeoJSON feature into a display label, longitude, latitude, and available street, city, state, and postcode fields. Keep provider-specific fields inside the adapter.
3. **Combine suggestions.** Show saved tenant addresses first, then provider suggestions. Start provider requests after at least three characters and a roughly 350 ms debounce; cancel stale requests when the query changes. Show loading, empty, and error states without treating a provider failure as a saved-address failure.
4. **Confirm the address and pin.** On provider selection, populate editable address fields. Let the shipper choose **Select on map** without a prior suggestion; the map click opens address confirmation with manually editable fields. Browser geolocation can propose a starting coordinate only after permission is granted. Require the shipper to confirm city, state, postcode, and address line before saving; a geocoder label is not proof of an exact delivery entrance.
5. **Save through Django.** Validate the confirmed fields and WGS84 coordinates, then call the existing Transit address-create endpoint. Use the returned address ID and point for trip search and the order payload. Do not create an address for every keystroke or map movement.
6. **Match nearby trips.** Keep exact matches working and use the selected address coordinates to find eligible trip endpoints within the POC search radius. Apply the same capacity, cargo, status, permission, and tenant filters. Make the radius explicit in backend configuration and API documentation; do not silently widen it when no trip matches.
7. **Verify the flow.** Add API-level tests for a saved address, a newly saved nearby address, a point outside the radius, invalid coordinates, and tenant isolation. Check the UI manually for keyboard suggestions, map lock/unlock, permission denial, pin confirmation, mobile layout, and the address ultimately sent in the booking request. Do not add rendered-content assertions.

## Acceptance criteria

- A user can find a real Indian place, edit missing details, place its pin, and save it once.
- A user can choose a pickup or drop-off directly on the map and enter its address details even when suggestions are unavailable.
- A newly saved pickup or drop-off point participates in trip discovery and is the address used by the booking request.
- Provider downtime leaves saved-address search usable and shows a clear message.
- Local testing does not depend on the public Photon demo being available for ordinary app use.
