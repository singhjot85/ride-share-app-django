# Book Delivery

The Stitch project `18237104655675357880` has Book Delivery screens for mobile and desktop in light and dark themes. The existing `/book/` Jinja template was empty. The host template already supplies the shared header, footer, theme switch, and mobile navigation.

This change adds the three-step booking interface to the host template with formatted page-specific CSS and documented JavaScript functions. Address suggestions, optional cargo categories, and trip results come from the tenant's Transit API. Recipient fields prefill from the current customer and remain editable. The frontend OrderService maps the existing order, trip, vehicle, and address commands plus the POC read endpoints. BaseService supplies authenticated idempotent commands.

Booking copy lives in `backend/labels/book_template_label.json` with English and Hindi values. `BookView.template_label_interface_type` loads it into `labels` for the Route, Cargo, and Trips includes. The template passes the label map to `book.js` for dynamic messages in the active language. The shared layout resolves its brand label from `users_template_label.json`.

The Route step renders an OpenFreeMap basemap immediately, then shows selected address markers. The trip list uses exact endpoint IDs and available weight. A selected trip's saved WGS84 geometry is served as authorized GeoJSON; locally pinned MapLibre assets draw it over OpenFreeMap tiles. Tile failure leaves text summaries visible. Zooming and reopening never call a routing service. The browser requests a real order with the existing price and recipient payload. Cargo is optional for trip filtering and is not sent to order creation. `MAP_STYLE_URL` configures the basemap. No schema migration is needed.

The existing driver trip creation still stores a straight line between endpoints; generating a road-following route through hosted OpenRouteService remains a separate driver-publishing task. This page renders the geometry actually saved on the trip, including any road-following local fixture. Payment timing is recorded by the order service; payment capture is outside this page.
