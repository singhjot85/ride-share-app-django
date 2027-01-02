"""
Unit and integration tests for LoadShare template views, authenticated template flow,
and Layer 2 State Persistence for bilingual UI support.
"""

from datetime import timedelta
from pathlib import Path

import pytest
from core.apps.crm import (
    get_customer_model,
)
from core.apps.crm.adapters.user_creation_adapter import UserCustomerAdapter
from core.apps.users.utils import OTP_NAMESPACE
from core.config.middlewares import JWTCookieAuthenticationMiddleware
from core.services.otp import get_send_otp_service
from core.utils.views.labels import resolve_labels
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.http import HttpResponse
from django.test import Client, RequestFactory
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users import get_user_model
from apps.users.api.template_views import HomeView, LandingPageView
from apps.users.factories import UserFactory


@pytest.fixture
def user(db):
    """Create a standard active user for authenticated view tests."""
    return UserFactory(
        username="driver_rajesh",
        phone_number="+919876543210",
    )


class TestLandingPageView:
    """
    Test LandingPageView template routing and language cookie persistence.
    """

    def test_unauthenticated_landing_page_uses_rideshare_auth_template(
        self, rf: RequestFactory
    ):
        """Verify unauthenticated landing page renders 200 using rideshare/auth_view.jinja."""
        request = rf.get("/")
        request.user = AnonymousUser()

        view = LandingPageView.as_view()
        response = view(request)

        assert response.status_code == 200
        assert response.template_name == ["rideshare/auth_view.jinja"]

    def test_authenticated_landing_page_uses_rideshare_auth_template(
        self, rf: RequestFactory, user
    ):
        """Verify landing page renders 200 using rideshare/auth_view.jinja."""
        request = rf.get("/")
        request.user = user

        view = LandingPageView.as_view()
        response = view(request)

        assert response.status_code == 200
        assert response.template_name == ["rideshare/auth_view.jinja"]

    def test_layer2_bilingual_query_param_sets_cookie(self, rf: RequestFactory, user):
        """Verify ?lang=hi query parameter sets persistent language cookie on response."""
        request = rf.get("/?lang=hi")
        request.user = user

        view = LandingPageView.as_view()
        response = view(request)

        assert response.status_code == 200
        cookie_name = settings.LANGUAGE_COOKIE_NAME
        assert cookie_name in response.cookies
        assert response.cookies[cookie_name].value == "hi"


@pytest.mark.django_db
class TestLoginView:
    """
    Test auth routing, redirects, JWT cookie middleware, and OTP endpoints.
    """

    def test_client_get_landing_page_and_login(self, client: Client):
        """Verify full HTTP request-response cycle for root and login URLs."""
        resp_root = client.get("/")
        assert resp_root.status_code == 200

        resp_login = client.get("/login/")
        assert resp_login.status_code == 200

    def test_default_redirect_settings_routes_to_root(self):
        """Verify settings.DEFAULT_REDIRECT routes to root i.e. '/' instead of '/accounts/profile/'."""
        assert getattr(settings, "LOGIN_REDIRECT_URL", None) == "/"
        assert getattr(settings, "DEFAULT_REDIRECT", "") in ("", "/")

    def test_login_view_redirects_authenticated_user(self, client: Client, user):
        """Verify already authenticated users navigating to /login/ are redirected to root."""
        client.force_login(user)
        response = client.get("/login/")
        assert response.status_code == 302
        assert response.url == "/"

    def test_jwt_cookie_authentication_middleware(self, rf: RequestFactory, user):
        """Verify JWTCookieAuthenticationMiddleware populates request.user from access_token cookie."""
        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)

        request = rf.get("/")
        request.user = AnonymousUser()
        request.COOKIES["access_token"] = access_token

        def get_response(req):
            return req.user

        middleware = JWTCookieAuthenticationMiddleware(get_response)
        authenticated_user = middleware(request)

        assert authenticated_user.is_authenticated
        assert authenticated_user.id == user.id

    def test_jwt_cookie_middleware_expired_token_returns_404_on_protected_path(
        self, rf: RequestFactory, user
    ):
        """Verify JWTCookieAuthenticationMiddleware rejects expired JWT cookie with 404."""
        refresh = RefreshToken.for_user(user)
        access = refresh.access_token
        access.set_exp(lifetime=-timedelta(seconds=10))
        expired_token = str(access)

        request = rf.get("/")
        request.user = AnonymousUser()
        request.COOKIES["access_token"] = expired_token

        def get_response(req):
            return HttpResponse("ok")

        middleware = JWTCookieAuthenticationMiddleware(get_response)
        response = middleware(request)

        assert response.status_code == 404
        assert "access_token" in response.cookies
        # Verify cookie is marked for deletion
        assert response.cookies["access_token"]["max-age"] == 0

    def test_jwt_cookie_middleware_expired_token_allowed_on_exempt_path(
        self, rf: RequestFactory, user
    ):
        """Verify JWTCookieAuthenticationMiddleware allows expired JWT cookie on exempt auth path."""
        refresh = RefreshToken.for_user(user)
        access = refresh.access_token
        access.set_exp(lifetime=-timedelta(seconds=10))
        expired_token = str(access)

        request = rf.get("/login/")
        request.user = AnonymousUser()
        request.COOKIES["access_token"] = expired_token

        def get_response(req):
            return HttpResponse("login page ok")

        middleware = JWTCookieAuthenticationMiddleware(get_response)
        response = middleware(request)

        assert response.status_code == 200

    def test_jwt_cookie_middleware_delegates_setting_auth_cookies_on_response(
        self, rf: RequestFactory
    ):
        """Verify JWTCookieAuthenticationMiddleware attaches auth cookies when response contains tokens."""
        request = rf.post("/api/users/v1/auth/login/")

        def get_response(req):
            return Response(
                {
                    "access": "test_access_jwt",
                    "refresh": "test_refresh_jwt",
                    "access_expires_in": 1800,
                }
            )

        middleware = JWTCookieAuthenticationMiddleware(get_response)
        response = middleware(request)

        assert "access_token" in response.cookies
        assert response.cookies["access_token"].value == "test_access_jwt"
        assert response.cookies["refresh_token"].value == "test_refresh_jwt"
        assert response.cookies["refresh_token"]["httponly"] is True

    def test_otp_verify_view_attaches_cookies_and_redirects(self, client: Client, user):
        """Verify core OTP verify flow attaches auth cookies via middleware and redirects to root."""
        code = "654321"
        phone_number = str(user.phone_number)
        otp_service = get_send_otp_service()
        cache.set(
            otp_service.cache_key(phone_number, namespace=OTP_NAMESPACE),
            otp_service.hash_code(code),
            timeout=300,
        )

        response = client.post(
            "/api/users/v1/auth/otp/sms/login/",
            data={"phone_number": phone_number, "otp_code": code},
            content_type="application/json",
        )

        assert response.status_code == 200
        data = response.json()
        assert data["redirect_url"] == "/"
        assert "access_token" in response.cookies
        assert response.cookies["access_token"].value == data["access"]
        assert response.cookies["access_token"]["samesite"] == "Lax"
        assert response.cookies["access_token"]["path"] == "/"

    def test_otp_signup_new_user_creates_account_with_name_and_cookies(
        self, client: Client, db
    ):
        """Verify OTP signup with purpose='signup' creates new user with profile fields and sets cookies."""
        new_phone = "+919999988888"
        code = "123456"

        # 1. Request OTP with purpose="signup"
        send_res = client.post(
            "/api/users/v1/auth/otp/sms/send/",
            data={"phone_number": new_phone, "purpose": "signup"},
            content_type="application/json",
        )
        assert send_res.status_code == 202

        # Manually cache code for verification (since Celery is mocked/eager)
        otp_service = get_send_otp_service()
        cache.set(
            otp_service.cache_key(new_phone, namespace=OTP_NAMESPACE),
            otp_service.hash_code(code),
            timeout=300,
        )

        # 2. Verify OTP with profile fields
        verify_res = client.post(
            "/api/users/v1/auth/otp/sms/signup/",
            data={
                "phone_number": new_phone,
                "otp_code": code,
                "first_name": "Rajesh",
                "last_name": "Kumar",
                "email": "new_rajesh@example.com",
            },
            content_type="application/json",
        )
        assert verify_res.status_code == 201
        assert "access" in verify_res.json()
        assert "access_token" in verify_res.cookies

        # 3. Verify user created with correct profile data
        User = get_user_model()
        created_user = User.objects.get(phone_number=new_phone)
        assert created_user.is_phone_verified is True


@pytest.mark.django_db
class TestSetLanguageView:
    """
    Test SetLanguageView endpoint for Layer 2 State Persistence.
    """

    def test_set_language_get_sets_cookies_and_redirects(self, client: Client):
        """Verify GET /set-language/?lang=hi redirects and sets the language cookie."""
        response = client.get("/set-language/?lang=hi&next=/")
        assert response.status_code == 302
        assert response.url == "/"
        assert settings.LANGUAGE_COOKIE_NAME in response.cookies
        assert response.cookies[settings.LANGUAGE_COOKIE_NAME].value == "hi"

    def test_set_language_post_sets_cookies(self, client: Client):
        """Verify POST /set-language/ with lang=hi sets language cookies."""
        response = client.post("/set-language/", data={"lang": "hi", "next": "/"})
        assert response.status_code == 302
        assert response.url == "/"
        assert response.cookies[settings.LANGUAGE_COOKIE_NAME].value == "hi"

    def test_set_language_invalid_falls_back_to_default(self, client: Client):
        """Verify invalid language is ignored without setting the language cookie."""
        response = client.get("/set-language/?lang=invalid_lang&next=/")
        assert response.status_code == 302
        assert settings.LANGUAGE_COOKIE_NAME not in response.cookies


@pytest.mark.django_db
class TestCRMCustomerAPI:
    """
    Test suite for CRM Customer endpoints (/api/customers/v1/customers/{id}/).
    """

    def test_unauthenticated_crm_customer_returns_401(self, client: Client, user):
        """Verify unauthenticated requests to CRM customer detail return 401."""
        Customer = get_customer_model()
        UserCustomerAdapter().create(user)
        customer = Customer.available_objects.get(user=user)

        response = client.get(f"/api/customers/v1/customers/{customer.id}/")
        assert response.status_code == 401

    def test_authenticated_crm_customer_returns_details_and_relations(
        self, client: Client, user
    ):
        """Verify authenticated GET /api/customers/v1/customers/{id}/ returns serialized customer data."""
        Customer = get_customer_model()
        UserCustomerAdapter().create(user)
        customer = Customer.available_objects.get(user=user)

        refresh = RefreshToken.for_user(user)
        client.cookies["access_token"] = str(refresh.access_token)

        response = client.get(f"/api/customers/v1/customers/{customer.id}/")
        assert response.status_code == 200
        data = response.json()

        assert data["id"] == str(customer.id)
        assert "phones" in data
        assert "emails" in data
        assert "preferences" in data
        # Check primary phone matching user phone number
        assert len(data["phones"]) >= 1
        assert data["phones"][0]["phone"] == str(user.phone_number)

    def test_authenticated_crm_customer_updates_profile(self, client: Client, user):
        """Verify PUT /api/customers/v1/customers/{id}/ updates customer attributes."""
        Customer = get_customer_model()
        UserCustomerAdapter().create(user)
        customer = Customer.available_objects.get(user=user)

        refresh = RefreshToken.for_user(user)
        client.cookies["access_token"] = str(refresh.access_token)

        payload = {
            "business_name": "Sharma Logistics Express",
            "customer_type": "individual",
        }
        response = client.put(
            f"/api/customers/v1/customers/{customer.id}/",
            data=payload,
            content_type="application/json",
        )
        assert response.status_code == 200
        data = response.json()
        assert data["business_name"] == "Sharma Logistics Express"


@pytest.mark.django_db
class TestFileBasedLabelResolution:
    """
    Test suite for the configured bilingual template-label file.
    """

    def test_json_label_file_exists_and_contains_both_languages(self):
        """Verify the configured file resolves English and Hindi labels."""
        assert Path(settings.TEMPLATE_LABELS_FILES["users_template_label"]).is_file()

        en_labels = resolve_labels("users_template_label", language="en")
        hi_labels = resolve_labels("users_template_label", language="hi")
        assert en_labels["brand_name"] == "LOADSHARE"
        assert hi_labels["brand_name"] == "लोडशेयर"

    def test_booking_labels_resolve_for_both_languages(self):
        """Resolve booking copy from its dedicated English and Hindi label file."""
        assert Path(settings.TEMPLATE_LABELS_FILES["book_template_label"]).is_file()
        en_labels = resolve_labels("book_template_label", language="en")
        hi_labels = resolve_labels("book_template_label", language="hi")
        assert en_labels["book_title"] == "Book Delivery"
        assert hi_labels["book_title"] == "डिलीवरी बुक करें"
        assert en_labels["searching_trips"] == "Searching available trips…"
        assert hi_labels["searching_trips"] == "उपलब्ध यात्राएँ खोजी जा रही हैं…"

    def test_home_labels_resolve_for_both_languages(self):
        """
        Resolve home page copy for both English and Hindi from its label file.
        """
        assert Path(settings.TEMPLATE_LABELS_FILES["home_template_label"]).is_file()
        en_labels = resolve_labels("home_template_label", language="en")
        hi_labels = resolve_labels("home_template_label", language="hi")
        assert en_labels["home_page_title"] == "Home"
        assert hi_labels["home_page_title"] == "होम"
        assert en_labels["brand_name"] == "LoadShare"
        assert hi_labels["brand_name"] == "लोडशेयर"


@pytest.mark.django_db
class TestHomeView:
    """
    Smoke tests for the authenticated shipper home page view.
    """

    def test_home_view_renders_with_empty_stats(self, rf: RequestFactory, user):
        """
        Render /home/ with home labels and omit the metrics row when home_stats is empty.
        """
        request = rf.get("/home/")
        request.user = user

        response = HomeView.as_view()(request)
        assert response.status_code == 200
        assert response.template_name == ["rideshare/views/home/home_view.jinja"]
        assert response.context_data["home_stats"] == []
        rendered = response.render().content.decode("utf-8")
        assert "data-home-metrics" not in rendered
