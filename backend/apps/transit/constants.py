"""
TextChoices enumerations for the Transit application.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class TripStatus(models.TextChoices):
    """
    Lifecycle states for a driver-published TransitTrip.
    """

    OPEN = "open", _("Open")
    IN_TRANSIT = "in_transit", _("In Transit")
    COMPLETED = "completed", _("Completed")
    CANCELLED = "cancelled", _("Cancelled")


class OrderStatus(models.TextChoices):
    """
    Booking lifecycle states for a TransitOrder.
    """

    PAYMENT_PENDING = "payment_pending", _("Payment Pending")
    REQUESTED = "requested", _("Requested")
    ACCEPTED = "accepted", _("Accepted")
    PICKED_UP = "picked_up", _("Picked Up")
    DELIVERED = "delivered", _("Delivered")
    REJECTED = "rejected", _("Rejected")
    EXPIRED = "expired", _("Expired")
    CANCELLED = "cancelled", _("Cancelled")
    BOUNCED = "bounced", _("Bounced")


class PaymentTiming(models.TextChoices):
    """
    Supported payment collection timing modes for a TransitOrder.
    """

    PAY_AT_REQUEST = "pay_at_request", _("Pay at Request")
    PAY_AFTER_ACCEPT = "pay_after_accept", _("Pay After Accept")


class OrderReviewReason(models.TextChoices):
    """
    Reasons an order is queued for operations triage in OrderReview.
    """

    BOUNCED = "bounced", _("Bounced")
    OTHER_CATEGORY = "other_category", _("Other Category")


class OrderReviewStatus(models.TextChoices):
    """
    Triage resolution states for an OrderReview record.
    """

    PENDING = "pending", _("Pending")
    CLEARED = "cleared", _("Cleared")
    REJECTED = "rejected", _("Rejected")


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


class DefaultTripReasons(models.TextChoices):
    """
    Default ``[System]`` reasons populated when a trip action omits a reason.
    """

    DEPARTED = "[System] Trip departed.", _("Departed")
    COMPLETED = "[System] Trip completed.", _("Completed")
    CANCELLED = "[System] Trip cancelled.", _("Cancelled")


class DefaultOrderReasons(models.TextChoices):
    """
    Default ``[System]`` reasons populated when an order action omits a reason.
    """

    ACCEPTED = "[System] Order accepted by driver.", _("Accepted")
    REJECTED = "[System] Order rejected by driver.", _("Rejected")
    CANCELLED = "[System] Order cancelled.", _("Cancelled")


class RouteProviderLogStatus(models.TextChoices):
    """
    Outcome statuses recorded on append-only RouteProviderLog entries.
    """

    SUCCEEDED = "succeeded", _("Succeeded")
    FAILED = "failed", _("Failed")


class TransitIntegrationKeyChoices(models.TextChoices):
    """
    Routing integration capability keys contributed by ``apps.transit``.

    Registered into ``core.apps.integrations.constants.IntegrationKeyChoices``
    during ``TransitConfig.ready()``.
    """

    OPENROUTESERVICE = "openrouteservice", _("OpenRouteService")


class TransitCredentialsNameChoices(models.TextChoices):
    """
    Routing credential provider names contributed by ``apps.transit``.

    Registered into ``core.apps.integrations.constants.CredentialsNameChoices``
    during ``TransitConfig.ready()``.
    """

    OPENROUTESERVICE = "openrouteservice", _("OpenRouteService")
