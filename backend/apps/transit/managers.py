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
from apps.transit.constants import OrderReviewStatus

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
        Return orders with at least one pending OrderReview entry.
        """
        return self.filter(reviews__status=OrderReviewStatus.PENDING).distinct()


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

    def _create_order_otp(
        self,
        order: AbstractTransitOrder,
        field_name: str,
        namespace: str,
        otp_code: str | None = None,
        *,
        commit: bool = True,
    ) -> str:
        otp_service = get_otp_service()
        if otp_code is None:
            raw_otp = otp_service.generate_code(length=6)
        else:
            raw_otp = otp_code.strip()
            if not raw_otp:
                raise ValidationError({field_name: _("OTP code cannot be blank.")})

        setattr(order, field_name, self.hash_delivery_otp(order, raw_otp))
        self.reset_otp_attempts(order, namespace=namespace)
        if commit:
            order.save(update_fields=[field_name])
        return raw_otp

    def _validate_order_otp(
        self,
        order: AbstractTransitOrder,
        field_name: str,
        namespace: str,
        otp_code: str,
    ) -> bool:
        max_attempts = app_settings.MAX_OTP_ATTEMPTS
        attempts = self.get_otp_attempts(order, namespace=namespace)
        if attempts >= max_attempts:
            raise ValidationError(
                {
                    "otp_attempts": _(
                        "OTP verification locked: maximum OTP attempts exceeded."
                    )
                }
            )

        stored_hash = getattr(order, field_name, "")
        candidate = (otp_code or "").strip()
        if stored_hash and candidate:
            expected_hash = self.hash_delivery_otp(order, candidate)
            if hmac.compare_digest(stored_hash, expected_hash):
                self.reset_otp_attempts(order, namespace=namespace)
                return True

        cache.set(
            self._attempts_cache_key(order, namespace=namespace),
            attempts + 1,
            timeout=app_settings.OTP_ATTEMPT_WINDOW_SECONDS,
        )
        return False

    def create_pickup_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str | None = None,
        *,
        commit: bool = True,
    ) -> str:
        """
        Generate (or accept) a pickup OTP, store its secret hash on ``order.pickup_otp``,
        and reset its Redis pickup failed-attempt counter.
        """
        return self._create_order_otp(
            order,
            "pickup_otp",
            PICKUP_OTP_NAMESPACE,
            otp_code=otp_code,
            commit=commit,
        )

    def validate_pickup_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str,
    ) -> bool:
        """
        Verify a candidate pickup OTP against ``order.pickup_otp`` using Redis throttling.
        """
        return self._validate_order_otp(
            order,
            "pickup_otp",
            PICKUP_OTP_NAMESPACE,
            otp_code,
        )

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
        """
        return self._create_order_otp(
            order,
            "delivery_otp",
            DELIVERY_OTP_NAMESPACE,
            otp_code=otp_code,
            commit=commit,
        )

    def validate_delivery_otp(
        self,
        order: AbstractTransitOrder,
        otp_code: str,
    ) -> bool:
        """
        Verify a candidate delivery OTP against the stored hash on ``order``.
        """
        return self._validate_order_otp(
            order,
            "delivery_otp",
            DELIVERY_OTP_NAMESPACE,
            otp_code,
        )
