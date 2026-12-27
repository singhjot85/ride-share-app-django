/**
 * OrderService.js: Transit API client for booking, discovery, and route display.
 *
 * Driver commands are exposed for shared clients, but the booking page uses only
 * shipper endpoints. The server enforces permissions for every request.
 */
(function (window) {
    "use strict";

    var root = "/api/transit/v1/";
    var urls = {
        orders: root + "orders/",
        trips: root + "trips/",
        vehicles: root + "vehicles/",
        addresses: root + "addresses/",
        addressSearch: root + "addresses/fuzzy-search/",
        cargoCategories: root + "cargo-categories/"
    };

    /** Return the shared HTTP client, failing clearly when scripts load out of order. */
    function base() {
        if (!window.BaseService) throw new Error("OrderService: BaseService must load first.");
        return window.BaseService;
    }

    /** Build a detail URL from a server-issued UUID. */
    function detail(collection, id) {
        if (!id) throw new Error("OrderService: A record ID is required.");
        return collection + encodeURIComponent(id) + "/";
    }

    /** Return a validated transit command result envelope. */
    function commandResult(data) {
        var result = base().assertObject(data, "transit command response");
        if (typeof result.success !== "boolean") {
            throw new Error("OrderService: Transit command response has no success flag.");
        }
        return result;
    }

    /** Fetch addresses matching a typed query (saved + backend Photon). */
    async function searchAddresses(query, options) {
        var localOnly = options && options.localOnly;
        var data = await base().request(urls.addressSearch, {
            data: localOnly ? { q: query, local_only: 1 } : { q: query },
            signal: options && options.signal
        });
        return base().extractCollection(data, "addresses");
    }

    /** Fetch one address by UUID. */
    async function getAddress(id) {
        return base().assertObject(await base().request(detail(urls.addresses, id)), "address");
    }

    /** Create a geocoded address with WGS84 coordinates. */
    async function createAddress(data) {
        return base().assertObject(await base().request(urls.addresses, {
            method: "POST", data: base().assertObject(data, "address request")
        }), "address");
    }

    /** Fetch the active cargo category catalogue. */
    async function listCargoCategories() {
        var data = await base().request(urls.cargoCategories);
        return base().extractCollection(data, "cargo categories");
    }

    /** Fetch open trips for exact endpoints and available weight. */
    async function findTrips(originId, destinationId, weightKg, categoryId, isHazardous) {
        var filters = {
            origin_id: originId, destination_id: destinationId, weight_kg: weightKg,
            cargo_category_id: categoryId, is_hazardous: isHazardous
        };
        var next = urls.trips;
        var trips = [];
        while (next) {
            var data = await base().request(next, { data: filters });
            trips.push.apply(trips, base().extractCollection(data, "trips"));
            next = data.next;
            filters = null;
        }
        return trips;
    }

    /** Fetch a trip's saved GeoJSON route and endpoint markers. */
    async function getTripRoute(id) {
        var data = base().assertObject(await base().request(detail(urls.trips, id) + "route/"), "trip route");
        if (data.type !== "FeatureCollection" || !Array.isArray(data.features)) {
            throw new Error("OrderService: Invalid trip route GeoJSON.");
        }
        return data;
    }

    /** Create a shipper order using the server's idempotency contract. */
    async function createOrder(data, key) {
        return commandResult(await base().requestCommand(
            urls.orders, "POST", base().assertObject(data, "order request"), key
        ));
    }

    /** Cancel an order that belongs to the current shipper or driver. */
    async function cancelOrder(id, data, key) {
        return commandResult(await base().requestCommand(
            detail(urls.orders, id) + "cancel/", "POST", data || {}, key
        ));
    }

    /** Accept or reject an order as its trip driver. */
    async function reviewOrder(id, action, data, key) {
        if (action !== "accept" && action !== "reject") throw new Error("OrderService: Invalid review action.");
        return commandResult(await base().requestCommand(
            detail(urls.orders, id) + action + "/", "POST", data || {}, key
        ));
    }

    /** Record a driver pickup or delivery OTP transition. */
    async function completeOrderStep(id, action, data, key) {
        if (action !== "pickup" && action !== "deliver") throw new Error("OrderService: Invalid order step.");
        return commandResult(await base().requestCommand(
            detail(urls.orders, id) + action + "/", "POST", base().assertObject(data, "order step"), key
        ));
    }

    /** Publish a driver trip with the existing transit create contract. */
    async function createTrip(data, key) {
        return commandResult(await base().requestCommand(
            urls.trips, "POST", base().assertObject(data, "trip request"), key
        ));
    }

    /** Depart, complete, or cancel a driver trip. */
    async function transitionTrip(id, action, data, key) {
        if (["depart", "complete", "cancel"].indexOf(action) === -1) {
            throw new Error("OrderService: Invalid trip action.");
        }
        return commandResult(await base().requestCommand(
            detail(urls.trips, id) + action + "/", "POST", data || {}, key
        ));
    }

    /** List vehicles visible to the authenticated driver. */
    async function listVehicles(customerId) {
        var data = await base().request(urls.vehicles, {
            data: customerId ? { customer: customerId } : null
        });
        return base().extractCollection(data, "vehicles");
    }

    /** Fetch one driver vehicle. */
    async function getVehicle(id) {
        return base().assertObject(await base().request(detail(urls.vehicles, id)), "vehicle");
    }

    /** Register a driver vehicle. */
    async function createVehicle(data) {
        return base().assertObject(await base().request(urls.vehicles, {
            method: "POST", data: base().assertObject(data, "vehicle request")
        }), "vehicle");
    }

    window.OrderService = {
        urls: urls,
        searchAddresses: searchAddresses,
        getAddress: getAddress,
        createAddress: createAddress,
        listCargoCategories: listCargoCategories,
        findTrips: findTrips,
        getTripRoute: getTripRoute,
        createOrder: createOrder,
        cancelOrder: cancelOrder,
        reviewOrder: reviewOrder,
        completeOrderStep: completeOrderStep,
        createTrip: createTrip,
        transitionTrip: transitionTrip,
        listVehicles: listVehicles,
        getVehicle: getVehicle,
        createVehicle: createVehicle
    };
})(window);
