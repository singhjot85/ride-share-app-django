/**
 * auth_customer.js: Persist customer_id client-side upon auth_view form submission.
 *
 * Wraps window.fetch on the auth gateway so that any successful /api/users/v1/auth/
 * login, signup, or OTP verification response extracts and stores ``customer_id``
 * in localStorage, sessionStorage, and cookie via CustomerService before redirect.
 */
(function (window) {
    "use strict";

    if (typeof window.fetch !== "function") {
        return;
    }

    var originalFetch = window.fetch.bind(window);

    function extractCustomerId(data) {
        if (!data || typeof data !== "object") {
            return null;
        }
        return (
            (data.user && data.user.customer && data.user.customer.id) ||
            (data.customer && data.customer.id) ||
            data.customer_id ||
            null
        );
    }

    window.fetch = async function (input, init) {
        var response = await originalFetch(input, init);
        var url = typeof input === "string" ? input : (input && input.url) || "";

        if (
            response.ok &&
            url.indexOf("/api/users/v1/auth/") !== -1 &&
            url.indexOf("/api/users/v1/auth/user/") === -1 &&
            window.CustomerService
        ) {
            try {
                var data = await response.clone().json();
                var customerId = extractCustomerId(data);
                if (customerId) {
                    window.CustomerService.setCustomerId(customerId);
                } else {
                    await window.CustomerService.resolveCustomerId();
                }
            } catch (e) {}
        }

        return response;
    };
})(window);
