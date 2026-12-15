"""
Model factories for the host Users application.

All target models are resolved dynamically via ``apps.users`` getters.
"""

from core.apps.users.factories import (  # noqa: F401
    OTPLogFactory,
    SocialAccountFactory,
    UserFactory as CoreUserFactory,
)

from apps.users import get_user_model

User = get_user_model()


class UserFactory(CoreUserFactory):
    """Factory for generating host User instances with driver and shipper flags."""

    class Meta:
        model = User

    is_driver = False
    is_shipper = False
