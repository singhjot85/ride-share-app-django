/** Saved tenant addresses with backend-proxied Photon suggestions. */
(function (window) {
    "use strict";

    /** Convert a provider suggestion returned by the backend into a form draft. */
    function toProviderSuggestion(item) {
        var line = item.address_line_1 || item.name || "";
        var city = item.city || "";
        var state = item.state || "";
        return {
            label: [line, city, state].filter(Boolean).join(", "),
            address_line_1: line,
            city: city,
            state: state,
            postal_code: item.postal_code || "",
            country: item.country || "IN",
            longitude: Number(item.longitude),
            latitude: Number(item.latitude),
            geocoder_place_id: item.geocoder_place_id || ""
        };
    }

    /** Search saved addresses and provider places through the Transit API. */
    async function search(query, options) {
        var signal = options && options.signal;
        var results = await window.OrderService.searchAddresses(query, { signal: signal });
        var saved = [];
        var provider = [];
        results.forEach(function (item) {
            if (item && item.id) saved.push(item);
            else if (item && Number.isFinite(Number(item.latitude)) && Number.isFinite(Number(item.longitude))) {
                provider.push(toProviderSuggestion(item));
            }
        });
        return { saved: saved, provider: provider, providerError: false };
    }

    window.AddressSearchService = { search: search };
})(window);
