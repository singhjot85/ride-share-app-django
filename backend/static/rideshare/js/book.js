/**
 * Book Delivery page controller. Reads addresses, categories, trips, and saved routes
 * from the Transit API. It never fabricates a trip or a successful booking.
 */
(function (window, document) {
    "use strict";

    var page = document.getElementById("book-page");
    if (!page) return;
    var language = document.documentElement.lang;
    var copy = resolveBookingCopy(JSON.parse(page.dataset.bookLabels), language);
    var service = window.OrderService;
    var source = document.getElementById("book-source");
    var destination = document.getElementById("book-destination");
    var cargoType = document.getElementById("book-cargo-type");
    var weight = document.getElementById("book-weight");
    var recipientName = document.getElementById("book-recipient-name");
    var recipientPhone = document.getElementById("book-recipient-phone");
    var payNow = document.getElementById("book-pay-now");
    var hazardous = document.getElementById("book-hazardous");
    var pageError = document.getElementById("book-page-error");
    var selectedAddresses = { source: null, destination: null };
    var categories = [];
    var currentStep = 1;
    var routeMap = null;
    var routeMarkers = [];
    var currentLocationMarker = null;
    var currentLocationCoordinate = null;
    var mapSelectionKind = null;
    var map = null;
    var bookingKey = null;
    var searchControllers = { source: null, destination: null };
    var pendingAddress = null;
    var pendingMapMarker = null;
    var addressSaving = false;

    /** Select the active language from the label map supplied by the template. */
    function resolveBookingCopy(rawCopy, activeLanguage) {
        return Object.fromEntries(Object.entries(rawCopy).map(function (entry) {
            var value = entry[1];
            return [entry[0], typeof value === "string" ? value : value[activeLanguage] || value.en];
        }));
    }

    /** Build a readable address from an API record without inserting HTML. */
    function addressLabel(address) {
        return [address.address_line_1, address.city, address.state].filter(Boolean).join(", ");
    }

    /** Show an API or validation error near the booking form. */
    function showError(error) {
        pageError.textContent = error && error.message ? error.message : String(error);
        pageError.hidden = false;
    }

    /** Use a saved address or a newly confirmed provider address in the booking flow. */
    function selectAddress(kind, address) {
        selectedAddresses[kind] = address;
        if (kind === "source" && currentLocationMarker) {
            currentLocationMarker.remove();
            currentLocationMarker = null;
        }
        document.getElementById("book-" + kind).value = addressLabel(address);
        document.getElementById("book-" + kind + "-results").hidden = true;
        bookingKey = null;
        updateSummary();
        updateRouteMap();
    }

    /** Discard an unconfirmed address and its temporary map marker. */
    function clearPendingAddress() {
        pendingAddress = null;
        if (pendingMapMarker) pendingMapMarker.remove();
        pendingMapMarker = null;
    }

    /** Ask the shipper to confirm a provider result or manually placed pin. */
    function confirmAddress(kind, suggestion, fromMap) {
        clearPendingAddress();
        pendingAddress = { kind: kind, suggestion: suggestion, fromMap: fromMap };
        var form = document.getElementById("book-address-form");
        ["address_line_1", "city", "state", "postal_code"].forEach(function (field) {
            form.elements[field].value = suggestion[field] || "";
        });
        if (fromMap && routeMap) {
            var color = window.getComputedStyle(page).getPropertyValue(
                kind === "source" ? "--color-primary" : "--color-secondary"
            ).trim();
            pendingMapMarker = new window.maplibregl.Marker({ color: color })
                .setLngLat([suggestion.longitude, suggestion.latitude]).addTo(routeMap);
        }
        document.getElementById("book-address-dialog").showModal();
    }

    /** Refresh the summary from the current API-backed selections and form fields. */
    function updateSummary() {
        var category = categories.find(function (item) { return item.id === cargoType.value; });
        document.getElementById("book-summary-source").textContent = source.value.trim() || copy.summary_route_empty;
        document.getElementById("book-summary-destination").textContent = destination.value.trim() || copy.summary_route_empty;
        document.getElementById("book-summary-cargo").textContent = category ? category.name : copy.summary_cargo_empty;
        document.getElementById("book-summary-weight").textContent = weight.value ? weight.value + " " + copy.weight_unit : copy.summary_weight_empty;
        document.getElementById("book-summary-payment").textContent = payNow.checked ? copy.pay_at_request : copy.summary_payment_default;
    }

    /** Search saved TransitAddress records and let the user select a real UUID. */
    async function searchAddress(kind, query) {
        var results = document.getElementById("book-" + kind + "-results");
        results.replaceChildren();
        if (searchControllers[kind]) searchControllers[kind].abort();
        if (query.trim().length < 2) {
            results.hidden = true;
            return;
        }
        results.textContent = copy.searching_addresses;
        results.hidden = false;
        var controller = new AbortController();
        searchControllers[kind] = controller;
        try {
            var matches = await window.AddressSearchService.search(query.trim(), {
                photonUrl: page.dataset.photonUrl,
                bias: currentLocationCoordinate,
                signal: controller.signal
            });
            if (document.getElementById("book-" + kind).value !== query) return;
            results.replaceChildren();
            matches.saved.forEach(function (address) {
                var button = document.createElement("button");
                button.type = "button";
                button.textContent = addressLabel(address);
                button.addEventListener("click", function () { selectAddress(kind, address); });
                results.appendChild(button);
            });
            matches.provider.forEach(function (suggestion) {
                var button = document.createElement("button");
                button.type = "button";
                button.textContent = suggestion.label + " · " + copy.provider_result;
                button.addEventListener("click", function () { confirmAddress(kind, suggestion, false); });
                results.appendChild(button);
            });
            if (matches.provider.length) {
                var attribution = document.createElement("p");
                attribution.className = "book-suggestions-attribution";
                attribution.textContent = copy.provider_attribution;
                results.appendChild(attribution);
            }
            if (matches.providerError) {
                var notice = document.createElement("p");
                notice.textContent = copy.provider_unavailable;
                results.appendChild(notice);
            }
            if (!results.childElementCount) {
                var empty = document.createElement("p");
                empty.textContent = copy.no_addresses_found;
                results.appendChild(empty);
            }
            results.hidden = results.childElementCount === 0;
        } catch (error) {
            if (error.name === "AbortError") return;
            showError(error);
        }
    }

    /** Load active cargo categories from the tenant's catalogue. */
    async function loadCategories() {
        try {
            categories = await service.listCargoCategories();
            cargoType.replaceChildren(new Option(copy.select_cargo_type_optional, ""));
            categories.forEach(function (category) {
                cargoType.add(new Option(category.name, category.id));
            });
        } catch (error) {
            cargoType.replaceChildren(new Option(copy.categories_unavailable, ""));
            showError(error);
        }
    }

    /** Prefill editable recipient fields from the authenticated customer profile. */
    async function loadRecipient() {
        if (!window.CustomerService) return;
        try {
            var customerId = await window.CustomerService.resolveCustomerId();
            if (!customerId) return;
            var customer = await window.CustomerService.getCustomer(
                window.CustomerService.endpoints(customerId).detail
            );
            var primaryPhone = customer.phones.find(function (phone) { return phone.isPrimary; });
            var phone = primaryPhone || customer.phones[0];
            if (!recipientName.value.trim()) {
                recipientName.value = customer.fullName || customer.businessName || "";
            }
            if (phone && !recipientPhone.value.trim()) recipientPhone.value = phone.phone;
        } catch (error) {
            showError(new Error(copy.customer_details_unavailable));
        }
    }

    /** Create the route-selection basemap before any address or trip is chosen. */
    function initRouteMap() {
        var mapText = document.getElementById("book-route-map-text");
        if (!window.maplibregl) {
            mapText.textContent = copy.map_library_unavailable_select;
            return;
        }
        try {
            routeMap = new window.maplibregl.Map({
                container: "book-route-map-canvas",
                style: page.dataset.mapStyle,
                center: [78.9629, 22.5937],
                zoom: 4
            });
            lockRouteMap();
            routeMap.on("click", function (event) {
                if (!mapSelectionKind) return;
                placeMapPin(mapSelectionKind, event.lngLat);
            });
            routeMap.on("error", function () {
                if (mapText.textContent.indexOf(copy.map_tiles_unavailable) === -1) {
                    mapText.textContent += copy.map_tiles_unavailable_summary;
                }
            });
        } catch (error) {
            routeMap = null;
            mapText.textContent = copy.map_unavailable;
        }
    }

    /** Disable direct map interaction outside explicit point-selection mode. */
    function lockRouteMap() {
        mapSelectionKind = null;
        document.getElementById("book-map-mode").textContent = copy.map_locked;
        document.getElementById("book-route-map-canvas").classList.remove("is-selecting");
        if (!routeMap) return;
        routeMap.dragPan.disable();
        routeMap.scrollZoom.disable();
        routeMap.doubleClickZoom.disable();
        routeMap.touchZoomRotate.disable();
        routeMap.boxZoom.disable();
        routeMap.keyboard.disable();
        routeMap.dragRotate.disable();
    }

    /** Unlock map interaction so the shipper can choose any pickup or drop-off point. */
    function selectOnMap(kind) {
        if (!routeMap) {
            showError(new Error(copy.map_unavailable));
            return;
        }
        pageError.hidden = true;
        mapSelectionKind = kind;
        document.getElementById("book-map-mode").textContent = copy.map_select_hint;
        document.getElementById("book-route-map-canvas").classList.add("is-selecting");
        routeMap.dragPan.enable();
        routeMap.scrollZoom.enable();
        routeMap.touchZoomRotate.enable();
    }

    /** Measure whether a pinpoint remains near the address used for its details. */
    function pinDistanceKm(address, position) {
        var lat1 = Number(address.latitude) * Math.PI / 180;
        var lat2 = position.lat * Math.PI / 180;
        var latDelta = lat2 - lat1;
        var lngDelta = (position.lng - Number(address.longitude)) * Math.PI / 180;
        var arc = Math.sin(latDelta / 2) ** 2
            + Math.cos(lat1) * Math.cos(lat2) * Math.sin(lngDelta / 2) ** 2;
        return 6371 * 2 * Math.atan2(Math.sqrt(arc), Math.sqrt(1 - arc));
    }

    /** Open address confirmation for a selected map point, even without suggestions. */
    function placeMapPin(kind, position) {
        var previous = selectedAddresses[kind];
        var nearby = previous && pinDistanceKm(previous, position) <= 10 ? previous : null;
        lockRouteMap();
        pageError.hidden = true;
        confirmAddress(kind, {
            address_line_1: nearby ? nearby.address_line_1 : "",
            city: nearby ? nearby.city : "",
            state: nearby ? nearby.state : "",
            postal_code: nearby ? nearby.postal_code : "",
            longitude: position.lng,
            latitude: position.lat,
            geocoder_place_id: ""
        }, true);
    }

    /** Mark the user's current position as the provisional starting point. */
    function locateUser(useAsAddress) {
        var mapText = document.getElementById("book-route-map-text");
        if (!navigator.geolocation) {
            mapText.textContent = copy.location_not_supported;
            return;
        }
        navigator.geolocation.getCurrentPosition(function (position) {
            currentLocationCoordinate = [position.coords.longitude, position.coords.latitude];
            if (useAsAddress) {
                if (routeMap) routeMap.flyTo({ center: currentLocationCoordinate, zoom: 14 });
                placeMapPin("source", { lng: position.coords.longitude, lat: position.coords.latitude });
                return;
            }
            if (currentLocationMarker) currentLocationMarker.remove();
            if (routeMap && !selectedAddresses.source) {
                var markerElement = document.createElement("span");
                markerElement.className = "book-current-marker";
                markerElement.title = copy.current_location;
                currentLocationMarker = new window.maplibregl.Marker({ element: markerElement })
                    .setLngLat(currentLocationCoordinate).addTo(routeMap);
                routeMap.flyTo({ center: currentLocationCoordinate, zoom: 13 });
            }
            if (!selectedAddresses.source) mapText.textContent = copy.current_location_hint;
        }, function () {
            mapText.textContent = copy.location_unavailable;
        }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    }

    /** Display selected address markers and fit the basemap to their bounds. */
    function updateRouteMap() {
        if (!routeMap) return;
        routeMarkers.forEach(function (marker) { marker.remove(); });
        routeMarkers = [];
        var bounds = new window.maplibregl.LngLatBounds();
        var colors = window.getComputedStyle(page);
        ["source", "destination"].forEach(function (kind) {
            var address = selectedAddresses[kind];
            if (!address || address.longitude === null || address.latitude === null) return;
            var coordinate = [Number(address.longitude), Number(address.latitude)];
            var color = kind === "source" ? "--color-primary" : "--color-secondary";
            routeMarkers.push(new window.maplibregl.Marker({
                color: colors.getPropertyValue(color).trim()
            }).setLngLat(coordinate).addTo(routeMap));
            bounds.extend(coordinate);
        });
        var visiblePoints = routeMarkers.length;
        if (currentLocationMarker && !selectedAddresses.source) {
            bounds.extend(currentLocationCoordinate);
            visiblePoints += 1;
        }
        if (visiblePoints === 2) routeMap.fitBounds(bounds, { padding: 48, maxZoom: 12 });
        else if (visiblePoints === 1) routeMap.flyTo({ center: bounds.getCenter(), zoom: 10 });
        var mapText = document.getElementById("book-route-map-text");
        mapText.textContent = routeMarkers.length === 2
            ? addressLabel(selectedAddresses.source) + " → " + addressLabel(selectedAddresses.destination) + copy.saved_route_after_selection
            : copy.route_map_hint;
    }

    /** Set the hazard filter when an inherently hazardous category is selected. */
    function updateCargoFields() {
        var category = categories.find(function (item) { return item.id === cargoType.value; });
        hazardous.checked = Boolean(category && category.is_hazardous);
        hazardous.disabled = Boolean(category && category.is_hazardous);
        updateSummary();
    }

    /** Require two distinct API-selected endpoints before advancing. */
    function validateRoute() {
        if (!selectedAddresses.source || !selectedAddresses.destination) {
            showError(new Error(copy.select_source_destination));
            return false;
        }
        if (selectedAddresses.source.id === selectedAddresses.destination.id) {
            showError(new Error(copy.different_destination));
            return false;
        }
        return true;
    }

    /** Validate parcel weight and recipient values required by OrderCreateSerializer. */
    function validateCargo() {
        if (!weight.reportValidity()) return false;
        if (!recipientName.reportValidity()) return false;
        recipientPhone.setCustomValidity(/^\+[1-9]\d{7,14}$/.test(recipientPhone.value.trim()) ? "" : copy.invalid_phone);
        return recipientPhone.reportValidity();
    }

    /** Show one wizard panel and update its active step button. */
    function showStep(step) {
        currentStep = step;
        if (step !== 1 && mapSelectionKind) lockRouteMap();
        page.querySelectorAll("[data-panel]").forEach(function (panel) {
            panel.hidden = Number(panel.dataset.panel) !== step;
        });
        page.querySelectorAll("[data-step]").forEach(function (tab) {
            var active = Number(tab.dataset.step) === step;
            tab.classList.toggle("is-active", active);
            if (active) tab.setAttribute("aria-current", "step");
            else tab.removeAttribute("aria-current");
        });
        if (routeMap && step === 1) routeMap.resize();
        if (map && step === 3) map.resize();
    }

    /** Add a text-only empty state when no real trip matches the filters. */
    function showEmptyTrips() {
        var list = document.getElementById("book-trips-list");
        var empty = document.createElement("div");
        empty.className = "book-card book-empty";
        empty.textContent = copy.no_trips;
        list.replaceChildren(empty);
    }

    /** Display one API trip with route and booking actions. */
    function renderTrip(trip) {
        var card = document.createElement("article");
        card.className = "book-card book-trip-card";
        var title = document.createElement("h3");
        title.textContent = trip.vehicle_name;
        var route = document.createElement("p");
        route.textContent = addressLabel(trip.origin) + " → " + addressLabel(trip.destination);
        var meta = document.createElement("p");
        meta.textContent = trip.remaining_weight_kg + " " + copy.weight_unit + " " + copy.available + " · ₹" + trip.price_per_kg + "/" + copy.weight_unit;
        var actions = document.createElement("div");
        actions.className = "book-trip-actions";
        var view = document.createElement("button");
        view.type = "button";
        view.className = "book-button book-button--secondary";
        view.textContent = copy.view_route;
        view.addEventListener("click", function () { renderMap(trip); });
        var request = document.createElement("button");
        request.type = "button";
        request.className = "book-button book-button--primary";
        request.textContent = copy.request_booking;
        request.addEventListener("click", function () { requestBooking(trip, request); });
        actions.append(view, request);
        card.append(title, route, meta, actions);
        return card;
    }

    /** Search open trips from the backend; the browser does no route calculation. */
    async function findTrips() {
        pageError.hidden = true;
        if (!validateRoute() || !validateCargo()) return;
        var list = document.getElementById("book-trips-list");
        list.textContent = copy.searching_trips;
        document.getElementById("book-trip-filter").textContent = copy.filtered_for + " " + weight.value + " " + copy.weight_unit;
        showStep(3);
        try {
            var trips = await service.findTrips(
                selectedAddresses.source.id, selectedAddresses.destination.id,
                weight.value, cargoType.value, hazardous.checked
            );
            list.replaceChildren();
            if (!trips.length) showEmptyTrips();
            else trips.forEach(function (trip) { list.appendChild(renderTrip(trip)); });
        } catch (error) {
            list.replaceChildren();
            showError(error);
        }
    }

    /** Draw saved GeoJSON in MapLibre and keep the route text visible if tiles fail. */
    async function renderMap(trip) {
        var mapCard = document.getElementById("book-map");
        var mapText = document.getElementById("book-map-text");
        mapCard.hidden = false;
        mapText.textContent = addressLabel(trip.origin) + " → " + addressLabel(trip.destination);
        if (map) { map.remove(); map = null; }
        try {
            var geojson = await service.getTripRoute(trip.id);
            var line = geojson.features.find(function (feature) { return feature.properties.kind === "route"; });
            if (!line || !line.geometry.coordinates.length) throw new Error(copy.saved_route_unavailable);
            if (!window.maplibregl) throw new Error(copy.map_library_unavailable_summary);
            map = new window.maplibregl.Map({
                container: "book-map-canvas",
                style: page.dataset.mapStyle,
                center: line.geometry.coordinates[0],
                zoom: 5
            });
            map.addControl(new window.maplibregl.NavigationControl(), "top-right");
            var colors = window.getComputedStyle(page);
            map.on("load", function () {
                map.addSource("trip-route", { type: "geojson", data: geojson });
                map.addLayer({ id: "trip-line", type: "line", source: "trip-route", filter: ["==", ["get", "kind"], "route"], paint: { "line-color": colors.getPropertyValue("--color-secondary").trim(), "line-width": 4 } });
                map.addLayer({ id: "trip-points", type: "circle", source: "trip-route", filter: ["in", ["get", "kind"], ["literal", ["origin", "destination"]]], paint: { "circle-color": colors.getPropertyValue("--color-primary").trim(), "circle-radius": 7, "circle-stroke-color": colors.getPropertyValue("--color-on-primary").trim(), "circle-stroke-width": 2 } });
                var bounds = new window.maplibregl.LngLatBounds();
                line.geometry.coordinates.forEach(function (coordinate) { bounds.extend(coordinate); });
                map.fitBounds(bounds, { padding: 36, maxZoom: 12 });
            });
            map.on("error", function () {
                if (mapText.textContent.indexOf(copy.map_tiles_unavailable) === -1) {
                    mapText.textContent += copy.map_tiles_unavailable_route_details;
                }
            });
        } catch (error) {
            mapText.textContent += " · " + error.message;
            showError(error);
        }
    }

    /** Submit a real order once, reusing its idempotency key after a network error. */
    async function requestBooking(trip, button) {
        if (!validateCargo() || !validateRoute()) return;
        if (!bookingKey || bookingKey.tripId !== trip.id) {
            bookingKey = { tripId: trip.id, key: window.crypto.randomUUID() };
        }
        button.disabled = true;
        var status = document.getElementById("book-request-status");
        status.hidden = false;
        status.dataset.state = "pending";
        status.textContent = copy.requesting_booking;
        try {
            var result = await service.createOrder({
                trip_id: trip.id,
                pickup_id: selectedAddresses.source.id,
                drop_id: selectedAddresses.destination.id,
                total_weight_kg: weight.value,
                price: (Number(weight.value) * Number(trip.price_per_kg)).toFixed(2),
                recipient_name: recipientName.value.trim(),
                recipient_phone: recipientPhone.value.trim(),
                payment_timing: payNow.checked ? "pay_at_request" : "pay_after_accept"
            }, bookingKey.key);
            if (!result.success) throw new Error(result.reason_code || copy.booking_rejected);
            status.dataset.state = "success";
            status.textContent = copy.booking_requested_order_id + " " + result.data.order_id;
        } catch (error) {
            status.dataset.state = "error";
            status.textContent = error.message;
            button.disabled = false;
        }
    }

    /** Wire form input, address search, and wizard controls to the page. */
    function bindEvents() {
        var addressDialog = document.getElementById("book-address-dialog");
        document.getElementById("book-address-cancel").addEventListener("click", function () {
            addressDialog.close();
        });
        addressDialog.addEventListener("cancel", function (event) {
            if (addressSaving) event.preventDefault();
        });
        addressDialog.addEventListener("close", clearPendingAddress);
        document.getElementById("book-address-form").addEventListener("submit", async function (event) {
            event.preventDefault();
            if (!pendingAddress || addressSaving) return;
            var form = event.currentTarget;
            var chosen = pendingAddress;
            var suggestion = chosen.suggestion;
            var saveButton = form.querySelector('[type="submit"]');
            var cancelButton = document.getElementById("book-address-cancel");
            addressSaving = true;
            saveButton.disabled = true;
            cancelButton.disabled = true;
            try {
                var address = await service.createAddress({
                    address_line_1: form.elements.address_line_1.value.trim(),
                    city: form.elements.city.value.trim(),
                    state: form.elements.state.value.trim(),
                    postal_code: form.elements.postal_code.value.trim(),
                    country: "IN",
                    longitude: suggestion.longitude,
                    latitude: suggestion.latitude,
                    geocoder_place_id: suggestion.geocoder_place_id
                });
                selectAddress(chosen.kind, address);
                if (chosen.fromMap) {
                    document.getElementById("book-route-map-text").textContent = copy.map_pin_ready;
                }
                addressDialog.close();
            } catch (error) {
                showError(error);
            } finally {
                addressSaving = false;
                saveButton.disabled = false;
                cancelButton.disabled = false;
            }
        });
        [source, destination].forEach(function (input) {
            var timer;
            var kind = input === source ? "source" : "destination";
            input.addEventListener("input", function () {
                selectedAddresses[kind] = null;
                document.getElementById("book-" + kind + "-results").hidden = true;
                if (mapSelectionKind) lockRouteMap();
                bookingKey = null;
                clearTimeout(timer);
                timer = setTimeout(function () { searchAddress(kind, input.value); }, 350);
                updateSummary();
                updateRouteMap();
            });
        });
        [cargoType, weight, recipientName, recipientPhone, payNow, hazardous].forEach(function (input) {
            input.addEventListener("input", function () { bookingKey = null; updateSummary(); });
        });
        cargoType.addEventListener("change", updateCargoFields);
        document.getElementById("book-use-location").addEventListener("click", function () { locateUser(true); });
        page.querySelectorAll("[data-map-select]").forEach(function (button) {
            button.addEventListener("click", function () { selectOnMap(button.dataset.mapSelect); });
        });
        page.querySelectorAll("[data-next], [data-step]").forEach(function (button) {
            button.addEventListener("click", function () {
                var step = Number(button.dataset.next || button.dataset.step);
                if (step > 1 && !validateRoute()) return;
                if (step > 2 && !validateCargo()) return;
                pageError.hidden = true;
                if (step === 3) findTrips();
                else showStep(step);
            });
        });
        document.getElementById("book-find-trips").addEventListener("click", findTrips);
    }

    if (!service) showError(new Error(copy.booking_service_unavailable));
    else {
        bindEvents();
        loadCategories();
        loadRecipient();
        updateSummary();
        showStep(currentStep);
        initRouteMap();
        locateUser(false);
    }
})(window, document);
