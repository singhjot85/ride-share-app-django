from __future__ import annotations

from decimal import Decimal

from core.utils.models import BaseModel
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, models
from django.utils.translation import gettext_lazy as _

import apps.transit
from apps.transit.constants import (
    DocType,
    OrderReviewReason,
    OrderReviewStatus,
)

MIN_CARGO_DESCRIPTION_LENGTH = 10


class AbstractCargoCategory(BaseModel):
    """
    Admin-editable catalogue of cargo classifications.

    Domain behaviour attaches to capability/compliance flags rather than hardcoded codes.
    """

    code = models.SlugField(
        max_length=50,
        unique=True,
        verbose_name=_("Category Code"),
    )
    name = models.CharField(max_length=100, verbose_name=_("Name"))
    is_hazardous = models.BooleanField(
        default=False,
        verbose_name=_("Is Hazardous"),
        help_text=_("Category represents inherently hazardous goods."),
    )
    is_perishable = models.BooleanField(
        default=False,
        verbose_name=_("Is Perishable"),
        help_text=_("Category represents time-sensitive perishable goods."),
    )
    requires_description = models.BooleanField(
        default=False,
        verbose_name=_("Requires Description"),
        help_text=_("Shipper must supply a detailed item description."),
    )
    requires_review = models.BooleanField(
        default=False,
        verbose_name=_("Requires Ops Review"),
        help_text=_("Orders with items in this category are flagged for ops review."),
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Is Active"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Cargo Category")
        verbose_name_plural = _("Cargo Categories")
        ordering = ("name",)

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class AbstractTransitCargo(BaseModel):
    """
    Individual cargo line item belonging to a TransitOrder.

    Enforces category description requirements, trip category exclusions,
    and hazardous cargo checks, and automatically flags parent orders for ops
    review when any cargo item belongs to a ``requires_review`` category.

    Relations:
        order (ForeignKey): Parent TransitOrder.
        category (ForeignKey): CargoCategory classification.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="cargo_items",
        verbose_name=_("Order"),
    )
    category = models.ForeignKey(
        settings.TRANSIT_CARGO_CATEGORY_MODEL,
        on_delete=models.PROTECT,
        related_name="cargo_items",
        verbose_name=_("Cargo Category"),
    )
    description = models.TextField(
        blank=True,
        default="",
        verbose_name=_("Description"),
    )
    weight_kg = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        verbose_name=_("Weight (kg)"),
    )
    pieces = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Pieces"),
    )
    declared_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name=_("Declared Value (INR)"),
    )
    currency = models.CharField(
        max_length=3,
        default="INR",
        verbose_name=_("Currency"),
    )
    is_fragile = models.BooleanField(
        default=False,
        verbose_name=_("Is Fragile"),
    )
    is_hazardous = models.BooleanField(
        default=False,
        verbose_name=_("Is Hazardous"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Transit Cargo")
        verbose_name_plural = _("Transit Cargo Items")

    def __str__(self) -> str:
        return f"{self.category.name} ({self.weight_kg} kg)"

    def clean(self) -> None:
        """
        Validate category description rules and trip cargo compatibility.

        Raises:
            ValidationError:
            - Description is missing or below minimum length when ``requires_description``.
            - Category is excluded by the order's trip.
            - Item or category is hazardous while the trip disallows hazardous cargo.
        """
        super().clean()
        if self.category_id and self.category.requires_description:
            if len((self.description or "").strip()) < MIN_CARGO_DESCRIPTION_LENGTH:
                raise ValidationError(
                    {
                        "description": _(
                            f"Description must be at least {MIN_CARGO_DESCRIPTION_LENGTH} characters "
                            f"for category '{self.category.name}'."
                        )
                    }
                )

        if self.order_id and self.order.trip_id:
            trip = self.order.trip
            if (
                self.category_id
                and trip.excluded_categories.filter(pk=self.category_id).exists()
            ):
                raise ValidationError(
                    {
                        "category": _(
                            f"Category '{self.category.name}' is excluded on this trip."
                        )
                    }
                )

            item_is_hazardous = self.is_hazardous or (
                self.category_id and self.category.is_hazardous
            )
            if item_is_hazardous and not trip.allows_hazardous:
                raise ValidationError(
                    _(
                        "Hazardous cargo cannot be booked on a trip where hazardous cargo is disallowed."
                    )
                )

    def save(self, *args, **kwargs) -> None:
        """
        Validate cargo compatibility and queue an ops review when required.

        Side effects:
        - Creates a pending ``OrderReview(reason="other_category")`` when the cargo
          category has ``requires_review=True``.
        """
        self.clean()
        super().save(*args, **kwargs)
        if self.category_id and self.category.requires_review and self.order_id:
            apps.transit.get_order_review_model().available_objects.get_or_create(
                order=self.order,
                reason=OrderReviewReason.OTHER_CATEGORY,
                status=OrderReviewStatus.PENDING,
            )


def cargo_document_upload_path(instance: AbstractCargoDocument, filename: str) -> str:
    """
    Build tenant-scoped upload path for private cargo documents.
    """
    schema_name = getattr(connection, "schema_name", "public") or "public"
    return f"{schema_name}/transit/documents/{instance.order_id}/{filename}"


class AbstractCargoDocument(BaseModel):
    """
    Shipping or compliance document attached to an order or cargo item.

    Relations:
        order (ForeignKey): Parent TransitOrder.
        cargo (ForeignKey): Optional TransitCargo item described by this document.
        uploaded_by (ForeignKey): Customer who uploaded the document.
    """

    order = models.ForeignKey(
        settings.TRANSIT_ORDER_MODEL,
        on_delete=models.CASCADE,
        related_name="documents",
        verbose_name=_("Order"),
    )
    cargo = models.ForeignKey(
        settings.TRANSIT_CARGO_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="documents",
        verbose_name=_("Cargo Item"),
    )
    file = models.FileField(
        upload_to=cargo_document_upload_path,
        verbose_name=_("Document File"),
    )
    doc_type = models.CharField(
        max_length=20,
        choices=DocType.choices,
        verbose_name=_("Document Type"),
    )
    name = models.CharField(
        max_length=255,
        verbose_name=_("Display Name"),
    )
    reference_number = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name=_("Reference Number"),
    )
    valid_until = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Valid Until"),
    )
    uploaded_by = models.ForeignKey(
        settings.CRM_CUSTOMER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_cargo_documents",
        verbose_name=_("Uploaded By"),
    )
    is_verified = models.BooleanField(
        default=False,
        verbose_name=_("Is Verified"),
    )

    class Meta:
        abstract = True
        verbose_name = _("Cargo Document")
        verbose_name_plural = _("Cargo Documents")

    def __str__(self) -> str:
        return f"{self.name} ({self.get_doc_type_display()})"
