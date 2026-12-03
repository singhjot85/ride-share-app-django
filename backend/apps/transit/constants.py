"""
TextChoices enumerations for the Transit application.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class TripStatus(models.TextChoices):
    """
    Lifecycle states for a driver-published TransitTrip.
    """

    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    IN_TRANSIT = "in_transit", _("In Transit")
    COMPLETED = "completed", _("Completed")
    CANCELLED = "cancelled", _("Cancelled")


class OrderStatus(models.TextChoices):
    """
    Booking lifecycle states for a TransitOrder.
    """

    REQUESTED = "requested", _("Requested")
    ACCEPTED = "accepted", _("Accepted")
    PICKED_UP = "picked_up", _("Picked Up")
    DELIVERED = "delivered", _("Delivered")
    REJECTED = "rejected", _("Rejected")
    EXPIRED = "expired", _("Expired")
    CANCELLED = "cancelled", _("Cancelled")


class DocType(models.TextChoices):
    """
    Supported regulatory and shipping document types for cargo items.
    """

    INVOICE = "invoice", _("Invoice")
    EWAY_BILL = "eway_bill", _("E-Way Bill")
    LR_NOTE = "lr_note", _("LR Note")
    OTHER = "other", _("Other")


class OrderEventRole(models.TextChoices):
    """
    Actor roles recorded on append-only OrderStatusEvent audit entries.
    """

    SHIPPER = "shipper", _("Shipper")
    DRIVER = "driver", _("Driver")
    SYSTEM = "system", _("System")
