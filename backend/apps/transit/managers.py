"""
Custom managers and querysets for Transit domain models.
"""

from __future__ import annotations

import hmac
import typing

from core.apps.users.services.otp.base import BaseOTPService
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.transit import app_settings

if typing.TYPE_CHECKING:
    from apps.transit.models_abstract import AbstractTransitOrder


class TransitOrderQuerySet(models.QuerySet):
    """
    QuerySet providing transit order filtering helpers.
    """

    def pending_ops_review(self):
        """
        Return orders flagged for ops review that have not yet been cleared.
        """
        return self.filter(needs_ops_review=True, reviewed_at__isnull=True)


class TransitOrderManager(
    models.Manager.from_queryset(queryset_class=TransitOrderQuerySet)
):
    """
    Manager for TransitOrder providing delivery OTP creation and verification hooks.
    """

    @staticmethod
    def hash_delivery_otp(order: AbstractTransitOrder, otp_code: str) -> str:
        """
        Compute an order-bound HMAC-SHA256 digest for a delivery OTP.

        Uses ``core.apps.users.services.otp.base.BaseOTPService.hash_code``
        salted with the order's UUID primary key so plain-text OTPs are never
        persisted in the database.
        """
        return BaseOTPService.hash_code(f"{order.pk}:{otp_code.strip()}")

    def create_delivery_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str | None = None,
        *,
        commit: bool = True,
    ) -> str:
        """
        Generate (or accept) a delivery OTP, store its secret hash on the order,
        and reset failed verification attempts to zero.

        Side effects:
            - Mutates ``order.delivery_otp`` (secret hash) and ``order.otp_attempts``.
            - Persists changes when ``commit=True``.

        Args:
            order (AbstractTransitOrder): Order receiving the delivery OTP.
            otp_code (str, optional): Explicit OTP string (mainly for tests).
                When omitted, generates a 6-digit numeric code via ``BaseOTPService``.
            commit (bool, optional): Save the order after setting the hash.
                Defaults to True.

        Returns:
            str: The raw plain-text OTP to dispatch to ``recipient_phone``.

        Raises:
            ValidationError: If an explicitly supplied ``otp_code`` is blank.
        """
        if otp_code is None:
            raw_otp = BaseOTPService.generate_code(length=6)
        else:
            raw_otp = otp_code.strip()
            if not raw_otp:
                raise ValidationError({"delivery_otp": _("OTP code cannot be blank.")})

        order.delivery_otp = self.hash_delivery_otp(order, raw_otp)
        order.otp_attempts = 0
        if commit and not order._state.adding:
            order.save(update_fields=["delivery_otp", "otp_attempts"])
        elif commit:
            order.save()
        return raw_otp

    def validate_delivery_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str,
        *,
        commit: bool = True,
    ) -> bool:
        """
        Verify a candidate delivery OTP against the stored hash on ``order``.

        Enforces ``app_settings.MAX_OTP_ATTEMPTS`` and increments ``otp_attempts``
        on invalid guesses.

        Side effects:
            - Increments and saves ``order.otp_attempts`` on failed attempts when
              ``commit=True``.

        Args:
            order (AbstractTransitOrder): Order being confirmed for delivery.
            otp_code (str): Candidate OTP submitted for verification.
            commit (bool, optional): Persist incremented ``otp_attempts`` on failure.
                Defaults to True.

        Returns:
            bool: True if the OTP matches; False if incorrect.

        Raises:
            ValidationError: If ``order.otp_attempts`` has already reached or
                exceeded ``app_settings.MAX_OTP_ATTEMPTS``.
        """
        max_attempts = app_settings.MAX_OTP_ATTEMPTS
        if order.otp_attempts >= max_attempts:
            raise ValidationError(
                {
                    "otp_attempts": _(
                        "Delivery confirmation locked: maximum OTP attempts exceeded."
                    )
                }
            )

        candidate = (otp_code or "").strip()
        if order.delivery_otp and candidate:
            expected_hash = self.hash_delivery_otp(order, candidate)
            if hmac.compare_digest(order.delivery_otp, expected_hash):
                return True

        order.otp_attempts += 1
        if commit and not order._state.adding:
            order.save(update_fields=["otp_attempts"])
        elif commit:
            order.save()
        return False
