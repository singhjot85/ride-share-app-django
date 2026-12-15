/**
 * profile.js: Orchestrates the /profile/ page lifecycle using CustomerService.
 *
 * Responsibilities:
 * - Fetch authenticated customer data via CustomerService.getCustomer().
 * - Render Identity, Dispatch Address, Phone Numbers, Email Addresses, and Documents.
 * - Handle Edit Profile, Edit/Add Address, Add Phone, Add Email, and Upload Document
 *   via a single reusable <dialog> modal without hardcoded or mocked data.
 */
(function (window, document) {
    "use strict";

    var state = {
        customerId: null,
        customer: null,
        activeSubmitHandler: null
    };

    /* ------------------------------------------------------------------
     * DOM Construction Helpers (XSS-safe textContent)
     * ------------------------------------------------------------------ */

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) {
            node.className = className;
        }
        if (text !== undefined && text !== null) {
            node.textContent = String(text);
        }
        return node;
    }

    function clearAndAppend(container, children) {
        if (!container) {
            return;
        }
        container.textContent = "";
        children.forEach(function (child) {
            if (child) {
                container.appendChild(child);
            }
        });
    }

    function createBadge(label, variant, iconName) {
        var badge = el("span", "ui-badge ui-badge--" + (variant || "verified"));
        badge.setAttribute("data-design-text-token", "label-sm");
        if (iconName) {
            var icon = el("span", "material-symbols-outlined ui-badge-icon ui-icon--filled", iconName);
            badge.appendChild(icon);
        }
        badge.appendChild(el("span", "", label));
        return badge;
    }

    function createInfoRow(opts) {
        var row = el("div", "ui-row" + (opts.rowClass ? " " + opts.rowClass : ""));
        var main = el("div", "ui-row-main" + (opts.alignTop ? " ui-row-main--top" : ""));
        var iconClass = "material-symbols-outlined ui-row-icon"
            + (opts.iconMuted ? " ui-row-icon--muted" : "")
            + (opts.alignTop ? " ui-row-icon--top" : "");
        main.appendChild(el("span", iconClass, opts.iconName));

        var textWrap = el("div", "ui-row-text");
        var title = el("span", "ui-row-title" + (opts.valueClass ? " " + opts.valueClass : ""), opts.title);
        title.setAttribute("data-design-text-token", "body-md");
        textWrap.appendChild(title);

        if (opts.subtitle) {
            var sub = el("span", "ui-row-subtitle", opts.subtitle);
            sub.setAttribute("data-design-text-token", "label-sm");
            textWrap.appendChild(sub);
        }
        main.appendChild(textWrap);
        row.appendChild(main);

        if (opts.badgeLabel || opts.onView) {
            var trailing = el("div", "ui-row-trailing");
            if (opts.badgeLabel) {
                trailing.appendChild(createBadge(opts.badgeLabel, opts.badgeVariant));
            }
            if (typeof opts.onView === "function") {
                var viewBtn = el("button", "ui-row-view-btn");
                viewBtn.type = "button";
                viewBtn.setAttribute("aria-label", "View document");
                viewBtn.appendChild(el("span", "material-symbols-outlined", "visibility"));
                viewBtn.addEventListener("click", opts.onView);
                trailing.appendChild(viewBtn);
            }
            row.appendChild(trailing);
        }
        return row;
    }

    function showBanner(message) {
        var banner = document.getElementById("profile-status-banner");
        if (!banner) {
            return;
        }
        if (!message) {
            banner.hidden = true;
            banner.textContent = "";
            return;
        }
        banner.textContent = message;
        banner.hidden = false;
    }

    /* ------------------------------------------------------------------
     * Section Renderers
     * ------------------------------------------------------------------ */

    function renderIdentity(customer) {
        var avatarEl = document.getElementById("profile-avatar");
        var nameEl = document.getElementById("profile-company-name");
        var metaEl = document.getElementById("profile-contact-meta");
        var badgeWrap = document.getElementById("profile-identity-badge");
        var typeEl = document.getElementById("profile-type-label");

        if (avatarEl) { avatarEl.textContent = customer.initials; }
        if (nameEl) { nameEl.textContent = customer.displayName; }
        if (metaEl) {
            var metaParts = [];
            if (customer.fullName && customer.fullName !== customer.displayName) {
                metaParts.push(customer.fullName);
            }
            metaParts.push("ID #" + customer.shortId);
            metaEl.textContent = metaParts.join(" · ");
        }
        if (badgeWrap) {
            var isActive = customer.status === "active";
            clearAndAppend(badgeWrap, [
                createBadge(
                    customer.statusLabel || "Active",
                    isActive ? "verified" : "neutral",
                    isActive ? "verified" : ""
                )
            ]);
        }
        if (typeEl) {
            typeEl.textContent = customer.customerTypeLabel;
        }
    }

    function renderAddress(customer) {
        var box = document.getElementById("profile-address-box");
        var addresses = customer.addresses || [];
        if (addresses.length === 0) {
            clearAndAppend(box, [el("p", "profile-empty-text", "No dispatch address saved yet.")]);
            return;
        }
        var primary = addresses.find(function (a) { return a.isPrimary; }) || addresses[0];
        clearAndAppend(box, [
            createInfoRow({
                title: primary.fullAddress,
                subtitle: primary.note,
                iconName: "location_on",
                alignTop: true,
                rowClass: "ui-row--top ui-row--address",
                valueClass: "ui-row-title--pretty"
            })
        ]);
    }

    function renderPhones(customer) {
        var list = document.getElementById("profile-phones-list");
        var phones = customer.phones || [];
        if (phones.length === 0) {
            clearAndAppend(list, [el("p", "profile-empty-text", "No phone numbers added yet.")]);
            return;
        }
        clearAndAppend(list, phones.map(function (phone) {
            return createInfoRow({
                title: phone.phone,
                subtitle: phone.phoneTypeLabel,
                iconName: phone.isPrimary ? "phone_iphone" : "call",
                iconMuted: !phone.isPrimary,
                badgeLabel: phone.badgeLabel,
                badgeVariant: phone.badgeVariant,
                valueClass: "ui-row-title--tabular"
            });
        }));
    }

    function renderEmails(customer) {
        var list = document.getElementById("profile-emails-list");
        var emails = customer.emails || [];
        if (emails.length === 0) {
            clearAndAppend(list, [el("p", "profile-empty-text", "No email addresses added yet.")]);
            return;
        }
        clearAndAppend(list, emails.map(function (item) {
            return createInfoRow({
                title: item.email,
                subtitle: item.emailTypeLabel,
                iconName: item.isPrimary ? "mail" : "alternate_email",
                iconMuted: !item.isPrimary,
                badgeLabel: item.badgeLabel,
                badgeVariant: item.badgeVariant,
                valueClass: "ui-row-title--break"
            });
        }));
    }

    function renderDocuments(customer) {
        var list = document.getElementById("profile-documents-list");
        var docs = customer.identifications || [];
        if (docs.length === 0) {
            clearAndAppend(list, [el("p", "profile-empty-text", "No KYC documents uploaded yet.")]);
            return;
        }
        var api = window.CustomerService.endpoints(customer.id);
        clearAndAppend(list, docs.map(function (doc) {
            return createInfoRow({
                title: doc.title,
                subtitle: doc.meta,
                iconName: doc.type === "pan_card" ? "badge" : "description",
                iconMuted: !doc.isVerified,
                badgeLabel: doc.badgeLabel,
                badgeVariant: doc.badgeVariant,
                rowClass: "ui-row--doc",
                valueClass: "ui-row-title--doc",
                onView: doc.documentUrl ? function () {
                    window.open(api.identificationDownload(doc.id), "_blank", "noopener");
                } : null
            });
        }));
    }

    function renderAll(customer) {
        state.customer = customer;
        renderIdentity(customer);
        renderAddress(customer);
        renderPhones(customer);
        renderEmails(customer);
        renderDocuments(customer);
    }

    /* ------------------------------------------------------------------
     * Modal & Form Helpers
     * ------------------------------------------------------------------ */

    function createField(cfg) {
        var wrap = el("label", "profile-field");
        if (cfg.type === "checkbox") {
            var cbWrap = el("label", "profile-field-checkbox");
            var cb = document.createElement("input");
            cb.type = "checkbox";
            cb.name = cfg.name;
            cb.checked = Boolean(cfg.value);
            cbWrap.appendChild(cb);
            cbWrap.appendChild(el("span", "", cfg.label));
            return cbWrap;
        }

        wrap.appendChild(el("span", "profile-field-label", cfg.label));
        var input;
        if (cfg.type === "select") {
            input = document.createElement("select");
            (cfg.options || []).forEach(function (opt) {
                var optionEl = document.createElement("option");
                optionEl.value = opt.value;
                optionEl.textContent = opt.label;
                if (opt.value === cfg.value) {
                    optionEl.selected = true;
                }
                input.appendChild(optionEl);
            });
        } else {
            input = document.createElement("input");
            input.type = cfg.type || "text";
            if (cfg.value !== undefined && cfg.value !== null && cfg.type !== "file") {
                input.value = String(cfg.value);
            }
            if (cfg.accept) {
                input.accept = cfg.accept;
            }
            if (cfg.placeholder) {
                input.placeholder = cfg.placeholder;
            }
        }
        input.name = cfg.name;
        input.className = "profile-field-input";
        if (cfg.required) {
            input.required = true;
        }
        wrap.appendChild(input);
        return wrap;
    }

    function openModal(title, fields, onSubmit) {
        var dialog = document.getElementById("profile-modal");
        var titleEl = document.getElementById("profile-modal-title");
        var fieldsWrap = document.getElementById("profile-modal-fields");
        var errBox = document.getElementById("profile-modal-error");
        if (!dialog || !fieldsWrap) {
            return;
        }
        titleEl.textContent = title;
        errBox.hidden = true;
        errBox.textContent = "";
        clearAndAppend(fieldsWrap, fields.map(createField));
        state.activeSubmitHandler = onSubmit;
        if (typeof dialog.showModal === "function") {
            dialog.showModal();
        }
    }

    function closeModal() {
        var dialog = document.getElementById("profile-modal");
        if (dialog && dialog.open) {
            dialog.close();
        }
        state.activeSubmitHandler = null;
    }

    /* ------------------------------------------------------------------
     * Action Handlers
     * ------------------------------------------------------------------ */

    function handleEditProfile() {
        if (!state.customer) {
            return;
        }
        var c = state.customer;
        var api = window.CustomerService.endpoints(c.id);
        openModal("Edit Profile", [
            {
                name: "customer_type",
                label: "Account Type",
                type: "select",
                value: c.customerType,
                options: [
                    { value: "individual", label: "Individual" },
                    { value: "business", label: "Business" }
                ]
            },
            { name: "business_name", label: "Business Name", value: c.businessName },
            { name: "first_name", label: "First Name", value: c.firstName },
            { name: "last_name", label: "Last Name", value: c.lastName }
        ], async function (formData) {
            var payload = {
                customer_type: formData.get("customer_type") || "individual",
                business_name: formData.get("business_name") || "",
                first_name: formData.get("first_name") || "",
                last_name: formData.get("last_name") || ""
            };
            await window.CustomerService.updateCustomerProfile(api.detail, payload);
            await loadProfile();
        });
    }

    function handleEditAddress() {
        if (!state.customer) {
            return;
        }
        var addresses = state.customer.addresses || [];
        var existing = addresses.find(function (a) { return a.isPrimary; }) || addresses[0] || {};
        var api = window.CustomerService.endpoints(state.customer.id);

        openModal(existing.id ? "Edit Dispatch Address" : "Add Dispatch Address", [
            {
                name: "address_type",
                label: "Address Type",
                type: "select",
                value: existing.addressType || "pickup",
                options: [
                    { value: "pickup", label: "Pickup" },
                    { value: "billing", label: "Billing" },
                    { value: "shipping", label: "Shipping" }
                ]
            },
            { name: "address_line_1", label: "Address Line 1", value: existing.addressLine1 || "", required: true },
            { name: "address_line_2", label: "Address Line 2", value: existing.addressLine2 || "" },
            { name: "landmark", label: "Landmark", value: existing.landmark || "" },
            { name: "city", label: "City", value: existing.city || "", required: true },
            { name: "state", label: "State", value: existing.state || "", required: true },
            { name: "postal_code", label: "Postal Code", value: existing.postalCode || "", required: true },
            { name: "country", label: "Country", value: existing.country || "India", required: true }
        ], async function (formData) {
            var payload = {
                address_type: formData.get("address_type"),
                address_line_1: formData.get("address_line_1"),
                address_line_2: formData.get("address_line_2"),
                landmark: formData.get("landmark"),
                city: formData.get("city"),
                state: formData.get("state"),
                postal_code: formData.get("postal_code"),
                country: formData.get("country"),
                is_primary: true
            };
            if (existing.id) {
                await window.CustomerService.updateAddress(api.addressDetail(existing.id), payload);
            } else {
                await window.CustomerService.createAddress(api.addresses, payload);
            }
            await loadProfile();
        });
    }

    function handleAddPhone() {
        if (!state.customer) {
            return;
        }
        var api = window.CustomerService.endpoints(state.customer.id);
        openModal("Add Phone Number", [
            { name: "phone", label: "Phone Number", type: "tel", placeholder: "+919820144829", required: true },
            {
                name: "phone_type",
                label: "Type",
                type: "select",
                value: "mobile",
                options: [
                    { value: "mobile", label: "Mobile" },
                    { value: "work", label: "Work" },
                    { value: "home", label: "Home" }
                ]
            },
            { name: "is_primary", label: "Set as primary", type: "checkbox", value: false }
        ], async function (formData) {
            await window.CustomerService.createPhone(api.phones, {
                phone: formData.get("phone"),
                phone_type: formData.get("phone_type"),
                is_primary: formData.get("is_primary") === "on"
            });
            await loadProfile();
        });
    }

    function handleAddEmail() {
        if (!state.customer) {
            return;
        }
        var api = window.CustomerService.endpoints(state.customer.id);
        openModal("Add Email Address", [
            { name: "email", label: "Email Address", type: "email", placeholder: "dispatch@company.in", required: true },
            {
                name: "email_type",
                label: "Type",
                type: "select",
                value: "work",
                options: [
                    { value: "work", label: "Work" },
                    { value: "personal", label: "Personal" },
                    { value: "billing", label: "Billing" }
                ]
            },
            { name: "is_primary", label: "Set as primary", type: "checkbox", value: false }
        ], async function (formData) {
            await window.CustomerService.createEmail(api.emails, {
                email: formData.get("email"),
                email_type: formData.get("email_type"),
                is_primary: formData.get("is_primary") === "on"
            });
            await loadProfile();
        });
    }

    function handleUploadDocument() {
        if (!state.customer) {
            return;
        }
        var api = window.CustomerService.endpoints(state.customer.id);
        openModal("Upload KYC Document", [
            {
                name: "type",
                label: "Document Type",
                type: "select",
                value: "gstin",
                options: [
                    { value: "gstin", label: "GSTIN Certificate" },
                    { value: "pan_card", label: "PAN Card" },
                    { value: "aadhaar", label: "Aadhaar" },
                    { value: "driving_license", label: "Driving License" }
                ]
            },
            { name: "document", label: "PDF Document", type: "file", accept: "application/pdf,.pdf", required: true }
        ], async function (formData) {
            await window.CustomerService.uploadIdentification(api.identifications, formData);
            await loadProfile();
        });
    }

    /* ------------------------------------------------------------------
     * Initialization
     * ------------------------------------------------------------------ */

    async function loadProfile() {
        if (!window.CustomerService) {
            showBanner("Customer service is unavailable.");
            return;
        }
        var id = await window.CustomerService.resolveCustomerId();
        if (!id) {
            showBanner("No customer profile is linked to this account yet.");
            return;
        }
        state.customerId = id;
        showBanner("");
        try {
            var customer = await window.CustomerService.getCustomer(
                window.CustomerService.endpoints(id).detail
            );
            renderAll(customer);
        } catch (error) {
            showBanner(error.message || "Unable to load customer profile.");
        }
    }

    function bindEvents() {
        var bindings = [
            ["btn-edit-profile-desktop", handleEditProfile],
            ["btn-edit-profile-mobile", handleEditProfile],
            ["btn-edit-address", handleEditAddress],
            ["btn-add-phone", handleAddPhone],
            ["btn-add-email", handleAddEmail],
            ["btn-upload-document", handleUploadDocument],
            ["btn-close-modal", closeModal],
            ["btn-cancel-modal", closeModal]
        ];
        bindings.forEach(function (pair) {
            var btn = document.getElementById(pair[0]);
            if (btn) {
                btn.addEventListener("click", pair[1]);
            }
        });

        var form = document.getElementById("profile-modal-form");
        if (form) {
            form.addEventListener("submit", async function (event) {
                event.preventDefault();
                if (!state.activeSubmitHandler) {
                    closeModal();
                    return;
                }
                var submitBtn = document.getElementById("btn-submit-modal");
                var errBox = document.getElementById("profile-modal-error");
                errBox.hidden = true;
                errBox.textContent = "";
                if (submitBtn) { submitBtn.disabled = true; }
                try {
                    await state.activeSubmitHandler(new FormData(form));
                    closeModal();
                } catch (error) {
                    errBox.textContent = error.message || "Failed to save changes.";
                    errBox.hidden = false;
                } finally {
                    if (submitBtn) { submitBtn.disabled = false; }
                }
            });
        }
    }

    document.addEventListener("DOMContentLoaded", function () {
        if (!document.getElementById("profile-root")) {
            return;
        }
        bindEvents();
        loadProfile();
    });

})(window, document);
