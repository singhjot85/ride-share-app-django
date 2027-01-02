"""
Consolidated development mock seeders for RideShare.
"""

from __future__ import annotations

from typing import Any

from core.apps.billing import (
    get_document_series_model,
    get_invoice_model,
    get_party_model,
    get_receipt_model,
    get_tax_rate_model,
)
from core.apps.billing.fixtures.seeder import BillingTemplateFixtureSeeder
from core.apps.crm import (
    get_customer_address_model,
    get_customer_email_model,
    get_customer_model,
    get_customer_phone_model,
    get_customer_preference_model,
    get_customer_preference_type_model,
)
from core.apps.crm.fixtures.seeder import CustomerPreferenceTypeSeeder
from core.apps.security.fixtures.seeder import SecurityKeyFixtureSeeder
from core.apps.users import get_user_model
from core.libraries.seeder import BaseSeeder, FileBasedLoader, GetorCreateObject
from django.conf import settings

from apps.transit import get_transit_address_model, get_vehicle_model

User = get_user_model()
Customer = get_customer_model()
CustomerPhone = get_customer_phone_model()
CustomerEmail = get_customer_email_model()
CustomerAddress = get_customer_address_model()
CustomerPreferenceType = get_customer_preference_type_model()
CustomerPreference = get_customer_preference_model()
TransitAddress = get_transit_address_model()
Vehicle = get_vehicle_model()
BillingParty = get_party_model()
BillingTaxRate = get_tax_rate_model()
BillingDocumentSeries = get_document_series_model()
BillingInvoice = get_invoice_model()
BillingReceipt = get_receipt_model()


class UserCreationMethod(GetorCreateObject):
    """Custom method selecting ``get_or_create_user`` vs ``get_or_create_superuser``."""

    def perform_seed(self, prepared_fields, seeder):
        """Create or fetch a regular user or superuser based on ``create_superuser``."""
        lookups, defaults, related_fields = self.split_fields(prepared_fields, seeder)
        is_superuser = defaults.pop("create_superuser", False)

        manager = self.model._default_manager
        create_fn = (
            manager.get_or_create_superuser
            if is_superuser
            else manager.get_or_create_user
        )
        kwargs = {**lookups, **defaults}
        instance, _ = create_fn(**kwargs)
        self._link_related_instances(instance, related_fields)
        return instance


class DevUserSeeder(BaseSeeder):
    """Development mock seeder for Users app with ``is_shipper`` and ``is_driver`` flags."""

    label = "dev_user_seeder"
    execution_order: int = 1
    loader = FileBasedLoader(
        dir_name="dev_users",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = UserCreationMethod(
        model=User,
        lookup_fields=["username"],
        default_fields=[
            "password",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "create_superuser",
            "is_shipper",
            "is_driver",
        ],
    )


class DevPublicUserSeeder(DevUserSeeder):
    """Development mock seeder for Users app in the public schema."""

    label = "dev_public_user_seeder"
    tenant_type: str = getattr(settings, "TENANT_TYPE_PUBLIC", "public")
    loader = FileBasedLoader(
        dir_name="public_users",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )


class DevCustomerPhoneSeeder(BaseSeeder):
    """Dev child seeder for customer phone numbers."""

    is_root: bool = False
    method = GetorCreateObject(
        model=CustomerPhone,
        lookup_fields=["customer", "phone"],
        default_fields=["phone_type", "is_primary"],
    )


class DevCustomerEmailSeeder(BaseSeeder):
    """Dev child seeder for customer email addresses."""

    is_root: bool = False
    method = GetorCreateObject(
        model=CustomerEmail,
        lookup_fields=["customer", "email"],
        default_fields=["email_type", "is_primary"],
    )


class DevCustomerAddressSeeder(BaseSeeder):
    """Dev child seeder for customer addresses."""

    is_root: bool = False
    method = GetorCreateObject(
        model=CustomerAddress,
        lookup_fields=["customer", "address_line_1", "city"],
        default_fields=[
            "state",
            "postal_code",
            "country",
            "address_type",
            "is_primary",
        ],
    )


class DevCustomerPreferenceTypeSeeder(BaseSeeder):
    """Dev seeder for additional customer preference types (e.g. theme)."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    loader = FileBasedLoader(
        dir_name="customer_preference_type",
        load_method=FileBasedLoader.LOAD_INDIVIDUAL,
    )
    method = GetorCreateObject(
        model=CustomerPreferenceType,
        lookup_fields=["code"],
        default_fields=["label", "data_type", "default_value", "values"],
    )


class DevCustomerPreferenceSeeder(BaseSeeder):
    """Dev child seeder for customer preferences."""

    is_root: bool = False
    method = GetorCreateObject(
        model=CustomerPreference,
        lookup_fields=["customer", "preference_type"],
        default_fields=["value"],
    )

    def set_preference_type(self, raw_value: Any) -> Any:
        """Resolve preference_type by string code or $ref lookup."""
        PreferenceType = get_customer_preference_type_model()
        if isinstance(raw_value, str):
            return PreferenceType.objects.get(code=raw_value)
        if isinstance(raw_value, dict) and "$ref" in raw_value:
            return PreferenceType.objects.get(**raw_value["$ref"])
        return raw_value


class DevCustomerSeeder(BaseSeeder):
    """Dev root seeder for customers, coordinating nested attributes via related_seeder_map."""

    label = "dev_customer_seeder"
    depends_on = [
        SecurityKeyFixtureSeeder,
        CustomerPreferenceTypeSeeder,
        DevCustomerPreferenceTypeSeeder,
        DevUserSeeder,
    ]
    execution_order: int = 2
    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    loader = FileBasedLoader(
        dir_name="dev_customer",
        load_method=FileBasedLoader.LOAD_INDIVIDUAL,
    )
    method = GetorCreateObject(
        model=Customer,
        related_seeder_map={
            "phones": DevCustomerPhoneSeeder,
            "emails": DevCustomerEmailSeeder,
            "addresses": DevCustomerAddressSeeder,
            "preferences": DevCustomerPreferenceSeeder,
        },
        lookup_fields=["first_name", "last_name"],
        default_fields=[
            "business_name",
            "customer_type",
            "status",
            "user",
            "phones",
            "emails",
            "addresses",
            "preferences",
        ],
    )


class DevTransitAddressSeeder(BaseSeeder):
    """Development mock seeder for TransitAddress highway/hub locations."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    loader = FileBasedLoader(
        dir_name="dev_transit_addresses",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=TransitAddress,
        lookup_fields=("geocoder_place_id",),
        default_fields=(
            "address_line_1",
            "address_line_2",
            "city",
            "state",
            "postal_code",
            "country",
            "point",
        ),
    )


class DevVehicleSeeder(BaseSeeder):
    """Development mock seeder for driver Vehicles."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    depends_on = [DevCustomerSeeder]
    loader = FileBasedLoader(
        dir_name="dev_vehicles",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=Vehicle,
        lookup_fields=("registration_number",),
        default_fields=(
            "owner",
            "registration_number",
            "make_model",
            "capacity_weight_kg",
            "is_active",
        ),
    )


class DevBillingPartySeeder(BaseSeeder):
    """Dev seeder for reusable RideShare billing issuer and recipient parties."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    execution_order: int = 3
    loader = FileBasedLoader(
        dir_name="dev_billing_parties",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=BillingParty,
        lookup_fields=("name",),
        default_fields=("party_type", "legal_name", "email", "phone", "address"),
    )


class DevBillingTaxRateSeeder(BaseSeeder):
    """Dev seeder for effective-dated Indian GST tax rates."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    execution_order: int = 3
    loader = FileBasedLoader(
        dir_name="dev_billing_tax_rates",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=BillingTaxRate,
        lookup_fields=("name", "country", "valid_from"),
        default_fields=("tax_type", "rate", "is_active"),
    )


class DevBillingDocumentSeriesSeeder(BaseSeeder):
    """Dev seeder for RideShare invoice and receipt numbering series."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    depends_on = [DevBillingPartySeeder]
    execution_order: int = 4
    loader = FileBasedLoader(
        dir_name="dev_billing_series",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=BillingDocumentSeries,
        lookup_fields=("doc_type", "prefix"),
        default_fields=("issuer", "suffix", "next_value"),
    )


class DevBillingInvoiceSeeder(BaseSeeder):
    """Dev seeder for sample inter-state, intra-state, and draft invoices."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    depends_on = [BillingTemplateFixtureSeeder, DevBillingDocumentSeriesSeeder]
    execution_order: int = 5
    loader = FileBasedLoader(
        dir_name="dev_billing_invoices",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=BillingInvoice,
        lookup_fields=("currency", "grand_total", "due_date"),
        default_fields=(
            "series",
            "template",
            "issuer",
            "recipient",
            "status",
            "issued_at",
            "payload",
        ),
    )


class DevBillingReceiptSeeder(BaseSeeder):
    """Dev seeder for a sample UPI payment receipt linked to an invoice."""

    schemas = [getattr(settings, "TENANT_TYPE_ORGANIZATION", "organization")]
    depends_on = [BillingTemplateFixtureSeeder, DevBillingDocumentSeriesSeeder]
    execution_order: int = 5
    loader = FileBasedLoader(
        dir_name="dev_billing_receipts",
        load_method=FileBasedLoader.LOAD_COMPILED,
    )
    method = GetorCreateObject(
        model=BillingReceipt,
        lookup_fields=("payment_ref",),
        default_fields=(
            "series",
            "template",
            "issuer",
            "recipient",
            "currency",
            "amount_paid",
            "payment_method",
            "paid_at",
            "issued_at",
            "payload",
        ),
    )
