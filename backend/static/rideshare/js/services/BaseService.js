/**
 * BaseService.js: Shared HTTP client, authentication, validation, and formatting utilities.
 *
 * Exposes ``window.BaseService`` for domain service modules under ``rideshare/js/services/``.
 * Handles:
 * - Cookie, CSRF token, and Bearer JWT header assembly.
 * - Single-flight access token refresh on HTTP 401 via ``/api/users/v1/auth/token/refresh/``.
 * - Query-string serialization, JSON/FormData dispatch, and DRF error parsing.
 * - Common payload assertions, collection extraction, and label/initials formatters.
 */
(function (window, document) {
    "use strict";

    var AUTH_REFRESH_URL = "/api/users/v1/auth/token/refresh/";
    var activeRefreshPromise = null;

    /**
     * Parse a named cookie from ``document.cookie``.
     * @param {string} name
     * @returns {string|null}
     */
    function getCookie(name) {
        var match = document.cookie.match(new RegExp("(?:^|;\\s*)" + name + "=([^;]*)"));
        return match ? decodeURIComponent(match[1]) : null;
    }

    /**
     * Set a persistent cookie with Lax SameSite policy.
     * @param {string} name
     * @param {string} value
     * @param {number} [maxAgeSeconds=31536000]
     */
    function setCookie(name, value, maxAgeSeconds) {
        var maxAge = typeof maxAgeSeconds === "number" ? maxAgeSeconds : 31536000;
        document.cookie =
            encodeURIComponent(name) +
            "=" +
            encodeURIComponent(value) +
            "; path=/; max-age=" +
            maxAge +
            "; SameSite=Lax";
    }

    /**
     * Resolve the active CSRF token.
     * @returns {string}
     */
    function getCSRFToken() {
        if (window.Core && typeof window.Core.getCSRFToken === "function") {
            return window.Core.getCSRFToken();
        }
        return getCookie("csrftoken") || "";
    }

    /**
     * Build standard authenticated HTTP headers.
     * @param {boolean} [isMultipart=false] - Omit Content-Type for FormData uploads.
     * @returns {Object}
     */
    function getAuthHeaders(isMultipart) {
        var headers = {
            "X-CSRFToken": getCSRFToken()
        };
        if (!isMultipart) {
            headers["Content-Type"] = "application/json";
        }
        var token = getCookie("access_token") || getCookie("loadshare_jwt");
        if (token) {
            headers["Authorization"] = "Bearer " + token;
        }
        return headers;
    }

    /**
     * Assert that an API endpoint string is non-empty.
     * @param {string} endpoint
     */
    function assertEndpoint(endpoint) {
        if (!endpoint || typeof endpoint !== "string") {
            throw new Error("BaseService: A valid API endpoint string is required.");
        }
    }

    /**
     * Assert that a value is a non-null plain object.
     * @param {*} data
     * @param {string} label
     * @returns {Object}
     */
    function assertObject(data, label) {
        if (!data || typeof data !== "object" || Array.isArray(data)) {
            throw new Error("BaseService: Invalid " + label + " payload.");
        }
        return data;
    }

    /**
     * Extract an array from either a raw array or a DRF paginated ``{ results: [] }`` response.
     * @param {*} data
     * @param {string} label
     * @returns {Array}
     */
    function extractCollection(data, label) {
        if (Array.isArray(data)) {
            return data;
        }
        if (data && typeof data === "object" && Array.isArray(data.results)) {
            return data.results;
        }
        throw new Error("BaseService: Expected collection for " + label + ".");
    }

    /**
     * Format a snake_case or lowercase token into Title Case.
     * @param {string} value
     * @param {string} [fallback=""]
     * @returns {string}
     */
    function formatLabel(value, fallback) {
        if (!value) {
            return fallback || "";
        }
        return String(value)
            .replace(/_/g, " ")
            .replace(/\b\w/g, function (c) {
                return c.toUpperCase();
            });
    }

    /**
     * Derive up to two uppercase initials from a display name.
     * @param {string} name
     * @param {string} [fallback="--"]
     * @returns {string}
     */
    function computeInitials(name, fallback) {
        var cleaned = String(name || "").trim();
        if (!cleaned) {
            return fallback || "--";
        }
        var parts = cleaned.split(/\s+/).filter(Boolean);
        if (parts.length === 1) {
            return parts[0].slice(0, 2).toUpperCase();
        }
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }

    /**
     * Extract a human-readable error message from a DRF error payload.
     * @param {*} payload
     * @param {number} status
     * @returns {string}
     */
    function parseApiError(payload, status) {
        if (!payload || typeof payload !== "object") {
            return "Request failed (HTTP " + status + ").";
        }
        if (typeof payload.detail === "string") {
            return payload.detail;
        }
        var messages = [];
        Object.keys(payload).forEach(function (key) {
            var val = payload[key];
            if (Array.isArray(val) && val.length > 0) {
                messages.push(formatLabel(key) + ": " + val.join(", "));
            } else if (typeof val === "string") {
                messages.push(formatLabel(key) + ": " + val);
            }
        });
        return messages.length > 0 ? messages.join(" | ") : "Request failed (HTTP " + status + ").";
    }

    /**
     * Attempt to refresh the active JWT access token (deduplicated across concurrent callers).
     * @returns {Promise<boolean>}
     */
    async function refreshAccessToken() {
        if (activeRefreshPromise) {
            return activeRefreshPromise;
        }
        activeRefreshPromise = (async function () {
            try {
                var refreshCookie = getCookie("refresh_token");
                var body = refreshCookie ? JSON.stringify({ refresh: refreshCookie }) : "{}";
                var response = await fetch(AUTH_REFRESH_URL, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCSRFToken()
                    },
                    credentials: "same-origin",
                    body: body
                });
                return response.ok;
            } catch (e) {
                return false;
            } finally {
                activeRefreshPromise = null;
            }
        })();
        return activeRefreshPromise;
    }

    /**
     * Execute an authenticated fetch request with automatic 401 token-refresh retry.
     *
     * @param {string} endpoint - Target API URL.
     * @param {Object} [options]
     * @param {string} [options.method="GET"] - HTTP method.
     * @param {Object|FormData|null} [options.data=null] - Body or query params for GET.
     * @param {boolean} [options.retryOn401=true] - Retry once after refreshing token on 401.
     * @param {Object} [options.headers] - Additional headers for the request.
     * @param {AbortSignal} [options.signal] - Optional abort signal for the request.
     * @returns {Promise<*>} Parsed JSON response payload (or null for empty/non-JSON responses).
     */
    async function request(endpoint, options) {
        assertEndpoint(endpoint);
        var opts = options || {};
        var method = (opts.method || "GET").toUpperCase();
        var data = opts.data || null;
        var retryOn401 = opts.retryOn401 !== false;
        var isFormData = typeof FormData !== "undefined" && data instanceof FormData;
        var url = endpoint;

        if (method === "GET" && data && typeof data === "object" && !isFormData) {
            var params = new URLSearchParams();
            Object.keys(data).forEach(function (key) {
                if (data[key] !== undefined && data[key] !== null && data[key] !== "") {
                    params.append(key, String(data[key]));
                }
            });
            var query = params.toString();
            if (query) {
                url += (url.indexOf("?") === -1 ? "?" : "&") + query;
            }
        }

        var fetchOptions = {
            method: method,
            headers: Object.assign(getAuthHeaders(isFormData), opts.headers || {}),
            credentials: "same-origin"
        };
        if (opts.signal) {
            fetchOptions.signal = opts.signal;
        }

        if (method !== "GET" && method !== "HEAD" && data !== null) {
            fetchOptions.body = isFormData ? data : JSON.stringify(data);
        }

        var response = await fetch(url, fetchOptions);
        if (response.status === 401 && retryOn401 && await refreshAccessToken()) {
            fetchOptions.headers = Object.assign(getAuthHeaders(isFormData), opts.headers || {});
            response = await fetch(url, fetchOptions);
        }

        var payload = null;
        var contentType = response.headers.get("content-type") || "";
        if (contentType.indexOf("application/json") !== -1) {
            payload = await response.json();
        }

        if (!response.ok) {
            var error = new Error(parseApiError(payload, response.status));
            error.status = response.status;
            error.payload = payload;
            throw error;
        }

        return payload;
    }

    /**
     * Send a mutating API command with one stable idempotency key.
     * @param {string} endpoint
     * @param {string} method
     * @param {Object} data
     * @param {string} [key] - Reuse this key when retrying the same command.
     * @returns {Promise<Object>}
     */
    function requestCommand(endpoint, method, data, key) {
        if (!key && (!window.crypto || typeof window.crypto.randomUUID !== "function")) {
            throw new Error("BaseService: Secure UUID generation is required for API commands.");
        }
        return request(endpoint, {
            method: method,
            data: data,
            headers: { "Idempotency-Key": key || window.crypto.randomUUID() }
        });
    }

    window.BaseService = {
        getCookie: getCookie,
        setCookie: setCookie,
        getCSRFToken: getCSRFToken,
        getAuthHeaders: getAuthHeaders,
        assertEndpoint: assertEndpoint,
        assertObject: assertObject,
        extractCollection: extractCollection,
        formatLabel: formatLabel,
        computeInitials: computeInitials,
        parseApiError: parseApiError,
        refreshAccessToken: refreshAccessToken,
        request: request,
        requestCommand: requestCommand
    };
})(window, document);
