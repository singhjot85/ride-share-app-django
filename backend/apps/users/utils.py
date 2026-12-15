"""
Host authentication validator and role-based post-auth redirect hooks.

Wired via ``CORE_USERS_SETTINGS["AUTH_LOGIN_VALIDATOR"]`` and
``CORE_USERS_SETTINGS["AUTH_REDIRECT_RESOLVER"]``.
"""

from typing import Any

from core.utils.views.template import _get_next_from_request, is_safe_redirect_url
from django.conf import settings
from rest_framework.exceptions import PermissionDenied


def validate_login_user(request: Any, user: Any) -> None:
    """
    Block driver accounts from signing in on the web portal.

    Staff and superusers are always permitted even if ``is_driver`` is set.
    Raises ``PermissionDenied`` (HTTP 403) before session/JWT issuance for drivers.
    """
    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return
    if getattr(user, "is_driver", False):
        raise PermissionDenied("Drivers cannot sign in on this route.")


def resolve_auth_redirect_url(
    request: Any,
    *,
    same_hosts_only: bool = True,
    user: Any = None,
) -> str:
    """
    Resolve post-authentication redirect URL based on ``next`` or user role.

    - Safe explicit ``next`` parameter takes precedence.
    - Superusers and staff route to ``/admin/``.
    - Shippers route to ``/home/``.
    - Default users route to ``settings.LOGIN_REDIRECT_URL`` (``"/"``).
    """
    target = _get_next_from_request(request)
    if target and is_safe_redirect_url(
        request, target, same_hosts_only=same_hosts_only
    ):
        return target

    if getattr(user, "is_superuser", False) or getattr(user, "is_staff", False):
        return "/admin/"

    if getattr(user, "is_shipper", False):
        return "/home/"

    return str(getattr(settings, "LOGIN_REDIRECT_URL", "/") or "/")
