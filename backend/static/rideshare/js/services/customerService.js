/**
 * customerService.js: Validated API client for the CRM Customer domain.
 *
 * Depends on ``BaseService`` (``rideshare/js/services/BaseService.js``).
 * Every service-level method accepts ``(endpoint, requestData)``, dispatches via
 * ``BaseService.request()``, validates the server payload, and returns a normalized
 * response object (or array of objects).
 */
(function (window, document) {
    "use strict";

    var CRM_CUSTOMERS_BASE = "/api/customers/v1/customers/";
    var CRM_PREFERENCE_TYPES_URL = "/api/customers/v1/customer-preference-types/";
    var AUTH_USER_URL = "/api/users/v1/auth/user/";

    function base() {
        if (!window.BaseService) {
            throw new Error("CustomerService: BaseService must be loaded before customerService.js.");
        }
        return window.BaseService;
    }

    /* ------------------------------------------------------------------
     * Customer ID Persistence & Resolution
     * ------------------------------------------------------------------ */

    /**
     * Persist the active customer ID across localStorage, sessionStorage, and cookie.
     * @param {string} customerId
     * @returns {string|null}
     */
    function setCustomerId(customerId) {
        if (!customerId) {
            return null;
        }
        var id = String(customerId);
        window.LOADSHARE_CUSTOMER_ID = id;
        try { localStorage.setItem("customer_id", id); } catch (e) {}
        try { sessionStorage.setItem("customer_id", id); } catch (e) {}
        base().setCookie("customer_id", id, 31536000);
        return id;
    }

    /**
     * Resolve the active customer ID synchronously from client storage, cookies, or DOM.
     * @returns {string|null}
     */
    function getCustomerId() {
        try {
            var localVal = localStorage.getItem("customer_id");
            if (localVal) { return localVal; }
        } catch (e) {}
        try {
            var sessionVal = sessionStorage.getItem("customer_id");
            if (sessionVal) { return sessionVal; }
        } catch (e) {}
        var cookieVal = base().getCookie("customer_id");
        if (cookieVal) {
            return cookieVal;
        }
        if (window.LOADSHARE_CUSTOMER_ID) {
            return String(window.LOADSHARE_CUSTOMER_ID);
        }
        var profileView = document.getElementById("view-profile");
        if (profileView && profileView.dataset.customerId) {
            return profileView.dataset.customerId;
        }
        var metaTag = document.querySelector('meta[name="customer-id"]');
        return metaTag ? metaTag.getAttribute("content") : null;
    }

    /**
     * Resolve the active customer ID: check client storage first, then fall back to
     * ``GET /api/users/v1/auth/user/`` (with automatic 401 token refresh via BaseService).
     * @returns {Promise<string|null>}
     */
    async function resolveCustomerId() {
        var cached = getCustomerId();
        if (cached) {
            return cached;
        }
        try {
            var data = await base().request(AUTH_USER_URL, { method: "GET" });
            var resolved = (data && data.customer && data.customer.id) || (data && data.customer_id) || null;
            return resolved ? setCustomerId(resolved) : null;
        } catch (e) {
            return null;
        }
    }

    /**
     * Build CRM endpoint URLs for a given customer ID.
     * @param {string} customerId
     * @returns {Object}
     */
    function endpoints(customerId) {
        var id = encodeURIComponent(customerId || "");
        var root = CRM_CUSTOMERS_BASE + id + "/";
        return {
            list: CRM_CUSTOMERS_BASE,
            detail: root,
            phones: root + "phones/",
            phoneDetail: function (phoneId) { return root + "phones/" + encodeURIComponent(phoneId) + "/"; },
            phoneSetPrimary: function (phoneId) { return root + "phones/" + encodeURIComponent(phoneId) + "/set-primary/"; },
            emails: root + "emails/",
            emailDetail: function (emailId) { return root + "emails/" + encodeURIComponent(emailId) + "/"; },
            emailSetPrimary: function (emailId) { return root + "emails/" + encodeURIComponent(emailId) + "/set-primary/"; },
            addresses: root + "addresses/",
            addressDetail: function (addressId) { return root + "addresses/" + encodeURIComponent(addressId) + "/"; },
            addressSetPrimary: function (addressId) { return root + "addresses/" + encodeURIComponent(addressId) + "/set-primary/"; },
            identifications: root + "identifications/",
            identificationDetail: function (identId) { return root + "identifications/" + encodeURIComponent(identId) + "/"; },
            identificationDownload: function (identId) { return root + "identifications/" + encodeURIComponent(identId) + "/download/"; },
            preferences: root + "preferences/",
            preferenceDetail: function (prefId) { return root + "preferences/" + encodeURIComponent(prefId) + "/"; },
            preferenceTypes: CRM_PREFERENCE_TYPES_URL
        };
    }

    /* ------------------------------------------------------------------
     * Domain Validators & Transformers
     * ------------------------------------------------------------------ */

    function transformPhone(raw) {
        var obj = base().assertObject(raw, "phone");
        if (!obj.phone) {
            throw new Error("CustomerService: Phone record is missing phone number.");
        }
        var typeLabel = base().formatLabel(obj.phone_type, "Phone");
        return {
            id: obj.id,
            customerId: obj.customer,
            phone: obj.phone,
            phoneType: obj.phone_type || "",
            phoneTypeLabel: obj.is_primary ? "Primary · " + typeLabel : typeLabel,
            isPrimary: Boolean(obj.is_primary),
            isVerified: Boolean(obj.is_verified),
            badgeLabel: obj.is_verified ? "Verified" : (obj.is_primary ? "Primary" : typeLabel),
            badgeVariant: obj.is_verified ? "verified" : "neutral"
        };
    }

    function transformEmail(raw) {
        var obj = base().assertObject(raw, "email");
        if (!obj.email) {
            throw new Error("CustomerService: Email record is missing email address.");
        }
        var typeLabel = base().formatLabel(obj.email_type, "Email");
        return {
            id: obj.id,
            customerId: obj.customer,
            email: obj.email,
            emailType: obj.email_type || "",
            emailTypeLabel: obj.is_primary ? "Primary · " + typeLabel : typeLabel,
            isPrimary: Boolean(obj.is_primary),
            isVerified: Boolean(obj.is_verified),
            badgeLabel: obj.is_verified ? "Verified" : (obj.is_primary ? "Primary" : typeLabel),
            badgeVariant: obj.is_verified ? "verified" : "neutral"
        };
    }

    function transformAddress(raw) {
        var obj = base().assertObject(raw, "address");
        var composed = obj.full_address || [
            obj.address_line_1,
            obj.address_line_2,
            obj.city,
            obj.state,
            obj.postal_code,
            obj.country
        ].filter(Boolean).join(", ");
        var typeLabel = base().formatLabel(obj.address_type, "Address");
        var noteParts = [typeLabel];
        if (obj.landmark) {
            noteParts.push(obj.landmark);
        }
        return {
            id: obj.id,
            customerId: obj.customer,
            addressType: obj.address_type || "",
            addressTypeLabel: typeLabel,
            isPrimary: Boolean(obj.is_primary),
            addressLine1: obj.address_line_1 || "",
            addressLine2: obj.address_line_2 || "",
            landmark: obj.landmark || "",
            city: obj.city || "",
            state: obj.state || "",
            postalCode: obj.postal_code || "",
            country: obj.country || "",
            fullAddress: composed,
            note: noteParts.join(" · ")
        };
    }

    function mapIdentificationBadge(status, isVerified) {
        if (isVerified || status === "verified") {
            return { label: "Verified", variant: "verified" };
        }
        if (status === "rejected" || status === "expired") {
            return { label: base().formatLabel(status), variant: "review" };
        }
        return { label: status ? base().formatLabel(status, "Pending") : "In Review", variant: "review" };
    }

    function transformIdentification(raw) {
        var obj = base().assertObject(raw, "identification");
        var badge = mapIdentificationBadge(obj.status, Boolean(obj.is_verified));
        var docPath = obj.document || "";
        var filename = docPath ? docPath.split("/").pop().split("?")[0] : "";
        var title = obj.identity_type_display || base().formatLabel(obj.type, "Document");
        var metaParts = [];
        if (filename) {
            metaParts.push(filename);
        }
        if (obj.verified_on) {
            metaParts.push("Verified " + String(obj.verified_on).slice(0, 10));
        } else if (obj.status) {
            metaParts.push(base().formatLabel(obj.status));
        }
        return {
            id: obj.id,
            customerId: obj.customer,
            type: obj.type || "",
            title: title,
            filename: filename,
            meta: metaParts.join(" · ") || "Uploaded document",
            documentUrl: docPath,
            status: obj.status || "",
            isVerified: Boolean(obj.is_verified),
            verifiedOn: obj.verified_on || null,
            details: obj.details || null,
            badgeLabel: badge.label,
            badgeVariant: badge.variant
        };
    }

    function transformPreference(raw) {
        var obj = base().assertObject(raw, "preference");
        return {
            id: obj.id,
            customerId: obj.customer,
            preferenceType: obj.preference_type,
            preferenceCode: obj.preference_code || "",
            preferenceLabel: obj.preference_label || "",
            value: obj.value
        };
    }

    function transformPreferenceType(raw) {
        var obj = base().assertObject(raw, "preference type");
        return {
            id: obj.id,
            code: obj.code || "",
            label: obj.label || "",
            dataType: obj.data_type || "",
            dataTypeDisplay: obj.data_type_display || "",
            defaultValue: obj.default_value,
            choices: Array.isArray(obj.choices) ? obj.choices : []
        };
    }

    function transformCustomer(raw) {
        var obj = base().assertObject(raw, "customer");
        if (!obj.id) {
            throw new Error("CustomerService: Customer record is missing id.");
        }
        var fullName = obj.full_name || [obj.first_name, obj.middle_name, obj.last_name].filter(Boolean).join(" ").trim();
        var displayName = obj.business_name || fullName || "Customer";
        return {
            id: obj.id,
            shortId: String(obj.id).slice(0, 8).toUpperCase(),
            suffix: obj.suffix || "",
            firstName: obj.first_name || "",
            middleName: obj.middle_name || "",
            lastName: obj.last_name || "",
            businessName: obj.business_name || "",
            fullName: fullName,
            displayName: displayName,
            initials: base().computeInitials(displayName, "CS"),
            customerType: obj.customer_type || "individual",
            customerTypeLabel: base().formatLabel(obj.customer_type, "Individual"),
            status: obj.status || "active",
            statusLabel: base().formatLabel(obj.status, "Active"),
            dateOfBirth: obj.date_of_birth || null,
            phones: Array.isArray(obj.phones) ? obj.phones.map(transformPhone) : [],
            emails: Array.isArray(obj.emails) ? obj.emails.map(transformEmail) : [],
            addresses: Array.isArray(obj.addresses) ? obj.addresses.map(transformAddress) : [],
            identifications: Array.isArray(obj.identifications) ? obj.identifications.map(transformIdentification) : [],
            preferences: Array.isArray(obj.preferences) ? obj.preferences.map(transformPreference) : [],
            raw: obj
        };
    }

    /* ------------------------------------------------------------------
     * Service-Level Customer API Methods
     * Each method accepts (endpoint, requestData) and returns a validated
     * and transformed response.
     * ------------------------------------------------------------------ */

    async function getCustomer(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        var transformed = transformCustomer(data);
        setCustomerId(transformed.id);
        return transformed;
    }

    async function createCustomer(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: base().assertObject(requestData, "customer request") });
        return transformCustomer(data);
    }

    async function updateCustomerProfile(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "PUT", data: base().assertObject(requestData, "customer update") });
        return transformCustomer(data);
    }

    async function listPhones(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "phones").map(transformPhone);
    }

    async function createPhone(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: base().assertObject(requestData, "phone request") });
        return transformPhone(data);
    }

    async function updatePhone(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "PUT", data: base().assertObject(requestData, "phone update") });
        return transformPhone(data);
    }

    async function setPrimaryPhone(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: requestData || {} });
        return transformPhone(data);
    }

    async function listEmails(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "emails").map(transformEmail);
    }

    async function createEmail(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: base().assertObject(requestData, "email request") });
        return transformEmail(data);
    }

    async function updateEmail(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "PUT", data: base().assertObject(requestData, "email update") });
        return transformEmail(data);
    }

    async function setPrimaryEmail(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: requestData || {} });
        return transformEmail(data);
    }

    async function listAddresses(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "addresses").map(transformAddress);
    }

    async function createAddress(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: base().assertObject(requestData, "address request") });
        return transformAddress(data);
    }

    async function updateAddress(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "PUT", data: base().assertObject(requestData, "address update") });
        return transformAddress(data);
    }

    async function setPrimaryAddress(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: requestData || {} });
        return transformAddress(data);
    }

    async function listIdentifications(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "identifications").map(transformIdentification);
    }

    async function uploadIdentification(endpoint, requestData) {
        var isFormData = typeof FormData !== "undefined" && requestData instanceof FormData;
        var body = isFormData ? requestData : base().assertObject(requestData, "identification upload");
        var data = await base().request(endpoint, { method: "POST", data: body });
        return transformIdentification(data);
    }

    async function updateIdentification(endpoint, requestData) {
        var isFormData = typeof FormData !== "undefined" && requestData instanceof FormData;
        var body = isFormData ? requestData : base().assertObject(requestData, "identification update");
        var data = await base().request(endpoint, { method: "PUT", data: body });
        return transformIdentification(data);
    }

    async function listPreferences(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "preferences").map(transformPreference);
    }

    async function createPreference(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "POST", data: base().assertObject(requestData, "preference request") });
        return transformPreference(data);
    }

    async function updatePreference(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "PUT", data: base().assertObject(requestData, "preference update") });
        return transformPreference(data);
    }

    async function listPreferenceTypes(endpoint, requestData) {
        var data = await base().request(endpoint, { method: "GET", data: requestData || null });
        return base().extractCollection(data, "preference types").map(transformPreferenceType);
    }

    /* ------------------------------------------------------------------
     * Legacy Compatibility Helpers (used by otp_signup.js & profile_state.js)
     * ------------------------------------------------------------------ */

    function extractPhone(customer) {
        if (!customer || !Array.isArray(customer.phones) || customer.phones.length === 0) {
            return null;
        }
        var primary = customer.phones.find(function (p) { return p.is_primary || p.isPrimary; });
        return (primary || customer.phones[0]).phone || null;
    }

    function extractEmail(customer) {
        if (!customer || !Array.isArray(customer.emails) || customer.emails.length === 0) {
            return null;
        }
        var primary = customer.emails.find(function (e) { return e.is_primary || e.isPrimary; });
        return (primary || customer.emails[0]).email || null;
    }

    function extractName(customer) {
        if (!customer) {
            return null;
        }
        if (customer.business_name || customer.businessName) {
            return customer.business_name || customer.businessName;
        }
        if (customer.full_name || customer.fullName) {
            return customer.full_name || customer.fullName;
        }
        return [customer.first_name, customer.middle_name, customer.last_name].filter(Boolean).join(" ").trim() || null;
    }

    function derivePreference(customer, code) {
        if (!customer || !Array.isArray(customer.preferences)) {
            return null;
        }
        var pref = customer.preferences.find(function (p) {
            return p.preference_code === code || p.preferenceCode === code;
        });
        return pref && pref.value ? String(pref.value).toLowerCase() : null;
    }

    function applySiteLanguage(langCode) {
        if (!langCode) {
            return;
        }
        if (typeof window.applyLanguage === "function") {
            window.applyLanguage(langCode);
            return;
        }
        base().setCookie("loadshare_lang", langCode, 31536000);
        try { localStorage.setItem("loadshare_lang", langCode); } catch (e) {}
    }

    function applySiteTheme(theme) {
        if ((theme === "light" || theme === "dark") && typeof window.applyTheme === "function") {
            window.applyTheme(theme);
        }
    }

    async function fetchCustomerData(customerId) {
        var id = customerId || await resolveCustomerId();
        if (!id) {
            return null;
        }
        try {
            var transformed = await getCustomer(endpoints(id).detail);
            return transformed.raw;
        } catch (error) {
            if (error && (error.status === 401 || error.status === 403 || error.status === 404)) {
                return null;
            }
            console.debug("CustomerService: Error fetching customer data:", error);
            return null;
        }
    }

    function populateProfile(customer) {
        if (!customer) {
            return;
        }
        var name = extractName(customer);
        var phone = extractPhone(customer);
        var email = extractEmail(customer);
        var nameEl = document.getElementById("profile-name");
        var phoneEl = document.getElementById("profile-phone");
        var emailEl = document.getElementById("profile-email");
        if (name && nameEl) { nameEl.textContent = name; }
        if (phone && phoneEl) { phoneEl.textContent = phone; }
        if (email && emailEl) { emailEl.textContent = email; }
    }

    async function updateCustomer(data) {
        var id = await resolveCustomerId();
        if (!id) {
            throw new Error("No customer ID available for update.");
        }
        var payload = {
            customer_type: (data && data.customer_type) || "individual"
        };
        if (data && (data.business_name || data.name)) {
            payload.business_name = data.business_name || data.name;
        } else if (data) {
            if (data.first_name) { payload.first_name = data.first_name; }
            if (data.last_name) { payload.last_name = data.last_name; }
        }
        await updateCustomerProfile(endpoints(id).detail, payload);
        var updated = await fetchCustomerData(id);
        if (updated) {
            populateProfile(updated);
        }
        return updated;
    }

    async function onLoginSuccess(customerId) {
        var customer = await fetchCustomerData(customerId);
        if (customer) {
            populateProfile(customer);
            applySiteLanguage(derivePreference(customer, "language"));
            applySiteTheme(derivePreference(customer, "theme"));
        }
        return customer;
    }

    window.CustomerService = {
        getCustomerId: getCustomerId,
        setCustomerId: setCustomerId,
        resolveCustomerId: resolveCustomerId,
        endpoints: endpoints,
        getCustomer: getCustomer,
        createCustomer: createCustomer,
        updateCustomerProfile: updateCustomerProfile,
        listPhones: listPhones,
        createPhone: createPhone,
        updatePhone: updatePhone,
        setPrimaryPhone: setPrimaryPhone,
        listEmails: listEmails,
        createEmail: createEmail,
        updateEmail: updateEmail,
        setPrimaryEmail: setPrimaryEmail,
        listAddresses: listAddresses,
        createAddress: createAddress,
        updateAddress: updateAddress,
        setPrimaryAddress: setPrimaryAddress,
        listIdentifications: listIdentifications,
        uploadIdentification: uploadIdentification,
        updateIdentification: updateIdentification,
        listPreferences: listPreferences,
        createPreference: createPreference,
        updatePreference: updatePreference,
        listPreferenceTypes: listPreferenceTypes,
        fetchCustomerData: fetchCustomerData,
        extractPhone: extractPhone,
        extractEmail: extractEmail,
        extractName: extractName,
        deriveLanguagePreference: function (c) { return derivePreference(c, "language"); },
        deriveThemePreference: function (c) { return derivePreference(c, "theme"); },
        applySiteLanguage: applySiteLanguage,
        applySiteTheme: applySiteTheme,
        populateProfile: populateProfile,
        updateCustomer: updateCustomer,
        onLoginSuccess: onLoginSuccess
    };

    document.addEventListener("DOMContentLoaded", function () {
        if (document.getElementById("view-profile") || document.getElementById("account-card")) {
            onLoginSuccess();
        }
    });

})(window, document);
