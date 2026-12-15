"""
Template views for the RideShare host Users application.
"""

from core.utils.views import CoreTemplateView


class LandingPageView(CoreTemplateView):
    """
    Template view serving the RideShare root login gateway on ``""``.
    """

    template_name = "rideshare/auth_view.jinja"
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
