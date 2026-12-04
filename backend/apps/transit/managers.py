"""
Custom managers and querysets for Transit domain models.
"""

from __future__ import annotations

import hmac
import typing

from core.services.otp import get_otp_service
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.transit import app_settings

if typing.TYPE_CHECKING:
    from apps.transit.models_abstract import AbstractTransitOrder

DELIVERY_OTP_NAMESPACE = "transit_delivery_otp"
PICKUP_OTP_NAMESPACE = "transit_pickup_otp"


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
    Manager for TransitOrder providing OTP hashing and Redis-backed verification hooks.
    """

    @staticmethod
    def hash_delivery_otp(order: AbstractTransitOrder, otp_code: str) -> str:
        """
        Compute an order-bound HMAC-SHA256 digest for an order OTP.

        Uses ``core.services.otp.OTPService.hash_code`` salted with the order's
        UUID primary key so plain-text OTPs are never persisted in the database.
        """
        otp_service = get_otp_service()
        return otp_service.hash_code(f"{order.pk}:{otp_code.strip()}")

    @staticmethod
    def _attempts_cache_key(
        order: AbstractTransitOrder,
        namespace: str = DELIVERY_OTP_NAMESPACE,
    ) -> str:
        """
        Return the schema- and order-scoped Redis key for failed OTP attempts.
        """
        otp_service = get_otp_service()
        return otp_service.make_attempts_key(str(order.pk), namespace=namespace)

    def get_otp_attempts(
        self,
        order: AbstractTransitOrder,
        namespace: str = DELIVERY_OTP_NAMESPACE,
    ) -> int:
        """
        Return current failed OTP attempt count from Redis for ``order``.
        """
        return int(cache.get(self._attempts_cache_key(order, namespace), 0))

    def reset_otp_attempts(
        self,
        order: AbstractTransitOrder,
        namespace: str = DELIVERY_OTP_NAMESPACE,
    ) -> None:
        """
        Clear the Redis failed OTP attempt counter for ``order``.
        """
        cache.delete(self._attempts_cache_key(order, namespace))

    def create_delivery_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str | None = None,
        *,
        commit: bool = True,
    ) -> str:
        """
        Generate (or accept) a delivery OTP, store its secret hash on the order,
        and reset its Redis failed-attempt counter.

        Side effects:
            - Mutates ``order.delivery_otp`` (secret hash).
            - Deletes any existing Redis attempt counter for this order.
            - Persists changes when ``commit=True``.

        Args:
            order (AbstractTransitOrder): Order receiving the delivery OTP.
            otp_code (str, optional): Explicit OTP string (mainly for tests).
                When omitted, generates a 6-digit numeric code via ``OTPService``.
            commit (bool, optional): Save the order after setting the hash.
                Defaults to True.

        Returns:
            str: The raw plain-text OTP to dispatch to ``recipient_phone``.

        Raises:
            ValidationError: If an explicitly supplied ``otp_code`` is blank.
        """
        otp_service = get_otp_service()
        if otp_code is None:
            raw_otp = otp_service.generate_code(length=6)
        else:
            raw_otp = otp_code.strip()
            if not raw_otp:
                raise ValidationError({"delivery_otp": _("OTP code cannot be blank.")})

        order.delivery_otp = self.hash_delivery_otp(order, raw_otp)
        self.reset_otp_attempts(order, namespace=DELIVERY_OTP_NAMESPACE)
        if commit:
            order.save(update_fields=["delivery_otp"])
        return raw_otp

    def validate_delivery_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str,
    ) -> bool:
        """
        Verify a candidate delivery OTP against the stored hash on ``order``.

        Enforces ``app_settings.MAX_OTP_ATTEMPTS`` using Redis attempt counters
        and clears the counter on successful verification.

        Side effects:
            - Increments or clears the Redis attempt counter for ``order``.

        Args:
            order (AbstractTransitOrder): Order being confirmed for delivery.
            otp_code (str): Candidate OTP submitted for verification.

        Returns:
            bool: True if the OTP matches; False if incorrect.

        Raises:
            ValidationError: If Redis attempt count has reached or exceeded
                ``app_settings.MAX_OTP_ATTEMPTS``.
        """
        max_attempts = app_settings.MAX_OTP_ATTEMPTS
        attempts = self.get_otp_attempts(order, namespace=DELIVERY_OTP_NAMESPACE)
        if attempts >= max_attempts:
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
                self.reset_otp_attempts(order, namespace=DELIVERY_OTP_NAMESPACE)
                return True

        cache.set(
            self._attempts_cache_key(order, namespace=DELIVERY_OTP_NAMESPACE),
            attempts + 1,
            timeout=app_settings.OTP_ATTEMPT_WINDOW_SECONDS,
        )
        return False
