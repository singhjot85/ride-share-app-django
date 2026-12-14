"""
Template views for the LoadShare host overrides application.

Provides server-rendered UI views for the root landing page, OTP authentication
flows, Layer 2 state persistence for bilingual (English & Hindi) support, and
direct file-based label resolution from the labels directory.
"""

import json
import logging
import os
from functools import lru_cache
from typing import Any

from core.apps.crm import get_customer_model
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from core.utils.views import CoreTemplateView, LabelDict
from django.conf import settings
from django.http import HttpRequest, HttpResponse

LOGGER = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = ("en", "hi")
DEFAULT_LANGUAGE = "en"
LANGUAGE_COOKIE_NAME = "loadshare_lang"
DJANGO_LANGUAGE_COOKIE_NAME = "django_language"
COOKIE_MAX_AGE = 365 * 24 * 60 * 60  # 1 year

Customer = get_customer_model()


def get_request_language(request: HttpRequest) -> str:
    """
    Determine the active UI language from query parameters, cookies, or default.

    Checks in order:
    1. ``?lang=`` query parameter.
    2. ``loadshare_lang`` cookie.
    3. ``django_language`` cookie.
    4. Django settings ``LANGUAGE_CODE``.

    Args:
        request (HttpRequest): Django request object.

    Returns:
        str: Validated language code ('en' or 'hi').
    """
    lang = request.GET.get("lang")
    if not lang:
        lang = request.COOKIES.get(LANGUAGE_COOKIE_NAME)
    if not lang:
        lang = request.COOKIES.get(DJANGO_LANGUAGE_COOKIE_NAME)
    if not lang:
        lang = getattr(settings, "LANGUAGE_CODE", DEFAULT_LANGUAGE)

    return lang if lang in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


@lru_cache(maxsize=16)
def load_labels_file(filename: str) -> dict[str, Any]:
    """
    Load a JSON label dictionary from the backend/labels directory.

    Args:
        filename (str): Name of the JSON file (e.g., 'en.json', 'hi.json').

    Returns:
        dict[str, Any]: Loaded dictionary or empty dict if not found.
    """
    file_path = os.path.join(settings.BASE_DIR, "labels", filename)
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            LOGGER.warning("Could not read labels file %s: %s", filename, exc)
    return {}


def get_language_labels(lang: str = "en") -> dict[str, str]:
    """
    Retrieve localized label dictionary for the specified language from json files.

    Args:
        lang (str): Target language code ('en' or 'hi').

    Returns:
        dict[str, str]: Dictionary mapping label keys to translated strings.
    """
    labels = load_labels_file(f"{lang}.json")
    if labels and isinstance(labels, dict):
        return labels

    multi_labels = load_labels_file("users_template_label.json")
    if multi_labels and isinstance(multi_labels, dict):
        return {
            k: (v.get(lang) or v.get("en") or "") if isinstance(v, dict) else str(v)
            for k, v in multi_labels.items()
        }

    return {}


class BaseLanguageTemplateView(CoreTemplateView):
    """
    Base TemplateView providing bilingual context, file-based labels,
    and Layer 2 cookie persistence.
    """

    def add_labels_context(self, context: dict) -> None:
        """
        Inject template labels directly from file-based dictionaries without database calls.

        Args:
            context (dict): The template context dictionary.
        """
        if "labels" not in context or not isinstance(context["labels"], LabelDict):
            current_lang = context.get("current_lang") or get_request_language(
                self.request
            )
            active_labels = get_language_labels(current_lang)
            context["labels"] = LabelDict(backend_labels=active_labels)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """
        Assemble template context with active language and localized labels
        retrieved directly from JSON files in the labels directory.

        Args:
            **kwargs: Keyword arguments passed to get_context_data.

        Returns:
            dict[str, Any]: Context dictionary with bilingual label maps and current language.
        """
        context = super().get_context_data(**kwargs)
        current_lang = get_request_language(self.request)
        context["current_lang"] = current_lang
        context["supported_languages"] = SUPPORTED_LANGUAGES

        # Load language-specific label dictionaries from backend/labels/
        labels_en = get_language_labels("en")
        labels_hi = get_language_labels("hi")
        active_labels = labels_hi if current_lang == "hi" else labels_en

        context["labels_en"] = labels_en
        context["labels_hi"] = labels_hi
        context["labels"] = LabelDict(backend_labels=active_labels)
        context["user"] = getattr(self.request, "user", None)
        context["phone"] = getattr(
            getattr(self.request, "user", None), "phone_number", None
        )
        return context

    def render_to_response(
        self, context: dict[str, Any], **response_kwargs: Any
    ) -> HttpResponse:
        """
        Render response and persist active language and customer ID in cookies.

        Args:
            context (dict[str, Any]): Template context dictionary.
            **response_kwargs: Extra keyword arguments passed to response class.

        Returns:
            HttpResponse: Rendered response with cookies attached.
        """
        response = super().render_to_response(context, **response_kwargs)
        requested_lang = self.request.GET.get("lang")
        if requested_lang and requested_lang in SUPPORTED_LANGUAGES:
            response.set_cookie(
                LANGUAGE_COOKIE_NAME,
                requested_lang,
                max_age=COOKIE_MAX_AGE,
                samesite="Lax",
            )
            response.set_cookie(
                DJANGO_LANGUAGE_COOKIE_NAME,
                requested_lang,
                max_age=COOKIE_MAX_AGE,
                samesite="Lax",
            )
        if customer := context.get("customer"):
            response.set_cookie(
                "customer_id",
                str(customer.id),
                max_age=COOKIE_MAX_AGE,
                samesite="Lax",
            )
        return response


class LandingPageView(BaseLanguageTemplateView):
    """
    Template view serving the LoadShare root landing page on ``""``.

    - If unauthenticated, renders core's ``core/views/auth_view.jinja`` in OTP-only mode.
    - If authenticated, renders ``user_landing_page.jinja`` with customer and bilingual context.
    """

    template_name = "user_landing_page.jinja"
    include_branding = True
    branding_assets = ("brand_logo", "favicon", "auth_hero")
    branding_asset_fallbacks = {
        "brand_logo": "/defaults/brand-logo.svg",
        "favicon": "/defaults/favicon.svg",
        "auth_hero": "/defaults/auth-hero.svg",
    }
    include_auth_routes = True
    include_otp_actions = True
    include_legal_routes = True
    include_redirect_url = True

    def _is_authenticated_request(self) -> bool:
        user = getattr(self.request, "user", None)
        return bool(user and user.is_authenticated)

    def get_template_names(self) -> list[str]:
        """Return core's auth view for anonymous visitors and landing dashboard for signed-in users."""
        if not self._is_authenticated_request():
            return ["core/views/auth_view.jinja"]
        return [self.template_name]

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """
        Assemble template context for the landing page.

        Args:
            **kwargs: Keyword arguments passed to get_context_data.

        Returns:
            dict[str, Any]: Template context dictionary for the landing page.
        """
        context = super().get_context_data(social_urls=False, **kwargs)
        default_redirect = getattr(settings, "DEFAULT_REDIRECT", "") or "/"
        context.setdefault("landing_page_url", default_redirect)
        context.setdefault("redirect_url", default_redirect)
        context.setdefault("page_title", "LoadShare - Route-Based Logistics")
        context.setdefault("page_label", "Logistics Overview")
        context.setdefault("auth_mode", "otp_only")
        context.setdefault("initial_tab", "signin")
        context.setdefault("initial_method", "phone-otp")

        # Inject customer model if authenticated
        if self._is_authenticated_request():
            user = self.request.user
            customer_data = UserCustomerAdapter().create(user)
            customer_id = customer_data.get("id")
            customer = (
                Customer.objects.filter(pk=customer_id)
                .prefetch_related(
                    "phones",
                    "emails",
                    "addresses",
                    "identifications",
                    "preferences__preference_type",
                )
                .first()
                if customer_id
                else None
            )
            context["customer"] = customer

        return context
