/** Saved tenant addresses with geocoder suggestions. */
(function (window) {
    "use strict";

    /** Convert a Photon GeoJSON feature into a provider-neutral suggestion. */
    function normalize(feature) {
        var properties = feature.properties || {};
        var coordinates = feature.geometry && feature.geometry.coordinates;
        if (!coordinates || coordinates.length < 2 || String(properties.countrycode).toUpperCase() !== "IN") return null;
        if (!Number.isFinite(Number(coordinates[0])) || !Number.isFinite(Number(coordinates[1]))) return null;
        var line = [properties.housenumber, properties.street || properties.name].filter(Boolean).join(" ");
        var city = properties.city || properties.locality || properties.county || "";
        return {
            label: [line, city, properties.state, properties.postcode].filter(Boolean).join(", "),
            address_line_1: line,
            city: city,
            state: properties.state || "",
            postal_code: properties.postcode || "",
            country: "IN",
            longitude: Number(coordinates[0]),
            latitude: Number(coordinates[1]),
            geocoder_place_id: [properties.osm_type, properties.osm_id].filter(Boolean).join(":")
        };
    }

    /** Query Photon using only search text and coarse location bias. */
    async function searchPhoton(query, photonUrl, bias, signal) {
        var baseUrl = new URL(photonUrl, window.location.origin);
        if (!baseUrl.pathname.endsWith("/")) baseUrl.pathname += "/";
        var url = new URL("api", baseUrl);
        url.searchParams.set("q", query);
        url.searchParams.set("countrycode", "IN");
        url.searchParams.set("limit", "5");
        if (bias) {
            url.searchParams.set("lat", String(bias[1]));
            url.searchParams.set("lon", String(bias[0]));
        }
        var response = await fetch(url, { signal: signal, credentials: "omit" });
        if (!response.ok) throw new Error("Photon search failed");
        var payload = await response.json();
        if (!Array.isArray(payload.features)) throw new Error("Invalid Photon response");
        return payload.features.map(normalize).filter(Boolean);
    }

    /** Search local saved addresses first; provider failure preserves local results. */
    async function search(query, options) {
        var saved = await window.OrderService.searchAddresses(query);
        var result = { saved: saved, provider: [], providerError: false };
        if (query.length < 3) return result;
        try {
            result.provider = await searchPhoton(query, options.photonUrl, options.bias, options.signal);
        } catch (error) {
            if (error.name === "AbortError") throw error;
            result.providerError = true;
        }
        return result;
    }

    window.AddressSearchService = { search: search };
})(window);
