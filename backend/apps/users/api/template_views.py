"""
Template views for the RideShare host Users application.
"""

from urllib.parse import urlparse

from core.apps.users import app_settings
from core.utils.views import CoreTemplateView
from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.shortcuts import redirect
from rest_framework.exceptions import PermissionDenied as DRFPermissionDenied

from apps.transit import app_settings as transit_settings
from apps.users.utils import resolve_auth_redirect_url, validate_login_user


class RideShareAuthDispatchMixin:
    """
    Shared dispatch guard for RideShare template views.

    - Enforces ``require_authenticated`` by redirecting anonymous users to ``/?next=...``.
    - Blocks non-staff drivers with HTTP 403 via ``validate_login_user``.
    - Redirects authenticated users away from login pages when ``redirect_authenticated_user`` is True.
    """

    require_authenticated: bool = False
    redirect_authenticated_user: bool = False

    def dispatch(self, request, *args, **kwargs):
        """Validate user role and handle auth/role-based redirects before rendering."""
        user = getattr(request, "user", None)
        is_authenticated = bool(user and user.is_authenticated)

        if self.require_authenticated and not is_authenticated:
            return redirect(f"/?next={request.path}")

        if is_authenticated:
            try:
                validate_login_user(request, user)
            except DRFPermissionDenied as exc:
                raise DjangoPermissionDenied(str(exc)) from exc

            if self.redirect_authenticated_user:
                target = resolve_auth_redirect_url(
                    request,
                    user=user,
                    same_hosts_only=app_settings.ONLY_ALLOW_IN_APP_REDIRECTS,
                )
                if (urlparse(target).path or "/") != request.path:
                    return redirect(target)

        return super().dispatch(request, *args, **kwargs)


class LandingPageView(RideShareAuthDispatchMixin, CoreTemplateView):
    """
    Template view serving the RideShare root login gateway on ``""``.
    """

    template_name = "rideshare/auth_view.jinja"
    redirect_authenticated_user = True
    include_branding = True
    branding_assets = ("brand_logo", "favicon", "auth_hero")
    branding_asset_fallbacks = {
        "brand_logo": "/defaults/app_icon_logo_light.svg",
        "favicon": "/defaults/app_favicon.svg",
        "auth_hero": "/defaults/hero_image.jpeg",
    }
    include_url_actions = True
    include_otp_actions = True
    include_auth_routes = True
    include_legal_routes = True
    include_redirect_url = True
    include_language_context = True
    include_labels = True


class RideShareAuthenticatedPageView(RideShareAuthDispatchMixin, CoreTemplateView):
    """
    Shared base view for authenticated RideShare shipper pages.
    """

    require_authenticated = True
    include_branding = True
    branding_assets = ("brand_logo", "favicon")
    branding_asset_fallbacks = {
        "brand_logo": "/defaults/app_icon_logo_light.svg",
        "favicon": "/defaults/app_favicon.svg",
    }
    include_auth_routes = True
    include_language_context = True
    include_labels = True


class HomeView(RideShareAuthenticatedPageView):
    """
    Authenticated shipper landing page served on ``/home/``.

    Loads bilingual home copy from ``home_template_label`` and exposes
    optional hero branding assets and backend-provided highlight metrics.
    """

    template_name = "rideshare/views/home/home_view.jinja"
    template_label_interface_type = "home_template_label"
    branding_assets = ("brand_logo", "favicon", "home_hero_light", "home_hero_dark")
    branding_asset_fallbacks = {
        "brand_logo": "/defaults/app_icon_logo_light.svg",
        "favicon": "/defaults/app_favicon.svg",
        "home_hero_light": "/defaults/home_hero_light.jpeg",
        "home_hero_dark": "/defaults/home_hero_dark.jpeg",
    }

    def get_context_data(self, **kwargs: object) -> dict[str, object]:
        """
        Provide optional home page highlight stats to the template.

        Returns:
            dict[str, object]: Template context including ``home_stats``
                (list of ``{"value": str, "label": str}`` dicts). Empty
                until backed by live corridor metrics.
        """
        context: dict[str, object] = super().get_context_data(**kwargs)
        # TODO: Replace with live corridor/dispatch stats from backend service
        # once metrics API is available. Expected shape:
        # [{"value": "14+", "label": "Active corridors"}, ...]
        context["home_stats"] = []
        return context


class CorridorView(RideShareAuthenticatedPageView):
    """
    Authenticated shipper corridor page served on ``/corridor/``.
    """

    template_name = "rideshare/views/corridor/corridor_view.jinja"


class ProfileView(RideShareAuthenticatedPageView):
    """
    Authenticated shipper profile page served on ``/profile/``.
    """

    template_name = "rideshare/views/profile/profile_view.jinja"


class BookView(RideShareAuthenticatedPageView):
    """
    Authenticated shipper booking page served on ``/book/``.
    """

    template_name = "rideshare/views/book/book_view.jinja"
    template_label_interface_type = "book_template_label"

    def get_context_data(self, **kwargs):
        """Provide map and geocoder settings to the booking page."""
        context = super().get_context_data(**kwargs)
        context["map_style_url"] = settings.MAP_STYLE_URL
        context["photon_url"] = (
            transit_settings.PUBLIC_PHOTON_URL
            if transit_settings.ENABLE_PUBLIC_PHOTON
            else settings.LOCAL_PHOTON_URL
        )
        return context
