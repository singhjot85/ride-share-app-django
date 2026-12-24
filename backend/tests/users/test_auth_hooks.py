"""
Tests for host auth login validator and role-based post-auth redirect resolver.
"""

import pytest
from core.apps.users.utils import OTP_NAMESPACE
from core.services.otp import get_send_otp_service
from django.core.cache import cache
from django.test import Client, RequestFactory
from rest_framework.exceptions import PermissionDenied

from apps.users.factories import UserFactory
from apps.users.utils import resolve_auth_redirect_url, validate_login_user


class TestValidateLoginUser:
    """Unit tests for validate_login_user hook."""

    def test_shipper_is_allowed(self, rf: RequestFactory):
        """Active shipper passes validation without error."""
        user = UserFactory.build(is_shipper=True, is_driver=False)
        validate_login_user(rf.post("/"), user)

    def test_driver_raises_permission_denied(self, rf: RequestFactory):
        """Non-staff driver is blocked with PermissionDenied."""
        user = UserFactory.build(is_driver=True, is_shipper=False)
        with pytest.raises(PermissionDenied):
            validate_login_user(rf.post("/"), user)

    def test_staff_and_superuser_allowed_even_if_driver(self, rf: RequestFactory):
        """Staff and superusers are never blocked by the driver gate."""
        staff = UserFactory.build(is_staff=True, is_driver=True)
        superuser = UserFactory.build(is_superuser=True, is_driver=True)
        validate_login_user(rf.post("/"), staff)
        validate_login_user(rf.post("/"), superuser)


class TestResolveAuthRedirectUrl:
    """Unit tests for resolve_auth_redirect_url hook."""

    def test_staff_and_superuser_route_to_admin(self, rf: RequestFactory):
        """Staff and superusers resolve to /admin/ when no next param is present."""
        request = rf.get("/login/")
        staff = UserFactory.build(is_staff=True)
        superuser = UserFactory.build(is_superuser=True)

        assert resolve_auth_redirect_url(request, user=staff) == "/admin/"
        assert resolve_auth_redirect_url(request, user=superuser) == "/admin/"

    def test_shipper_routes_to_home(self, rf: RequestFactory):
        """Shipper resolves to /home/."""
        request = rf.get("/login/")
        shipper = UserFactory.build(is_shipper=True)

        assert resolve_auth_redirect_url(request, user=shipper) == "/home/"

    def test_safe_next_param_overrides_role_default(self, rf: RequestFactory):
        """Explicit safe next parameter takes precedence over role default."""
        request = rf.get("/login/?next=/orders/")
        staff = UserFactory.build(is_staff=True)

        assert resolve_auth_redirect_url(request, user=staff) == "/orders/"

    def test_unsafe_external_next_ignored(self, rf: RequestFactory):
        """External open-redirect target is ignored in favor of role default."""
        request = rf.get("/login/?next=https://evil.example.com/phish")
        staff = UserFactory.build(is_staff=True)

        assert resolve_auth_redirect_url(request, user=staff) == "/admin/"


@pytest.mark.django_db
class TestAuthHooksIntegration:
    """Integration tests proving core auth endpoints and /login/ invoke host hooks."""

    def test_password_login_allows_driver_with_tokens(self, client: Client):
        """Driver password login succeeds on API endpoints with JWT tokens."""
        driver = UserFactory(
            username="driver_allowed_api",
            password="StrongPass123!",  # pragma: allowlist secret
            is_driver=True,
        )
        res = client.post(
            "/api/users/v1/auth/password/login/",
            data={
                "username": driver.username,
                "password": "StrongPass123!",  # pragma: allowlist secret
            },
            content_type="application/json",
        )
        assert res.status_code == 200
        body = res.json()
        assert body["access"]
        assert body["refresh"]
        assert body["user"]["username"] == driver.username

    def test_password_login_routes_staff_to_admin_and_shipper_to_home(
        self, client: Client
    ):
        """Staff gets redirect_url='/admin/' and shipper gets redirect_url='/home/'."""
        staff = UserFactory(
            username="staff_admin_route",
            password="StrongPass123!",  # pragma: allowlist secret
            is_staff=True,
        )
        staff_res = client.post(
            "/api/users/v1/auth/password/login/",
            data={
                "username": staff.username,
                "password": "StrongPass123!",  # pragma: allowlist secret
            },
            content_type="application/json",
        )
        assert staff_res.status_code == 200
        assert staff_res.json()["redirect_url"] == "/admin/"

        shipper = UserFactory(
            username="shipper_home_route",
            password="StrongPass123!",  # pragma: allowlist secret
            is_shipper=True,
        )
        shipper_res = client.post(
            "/api/users/v1/auth/password/login/",
            data={
                "username": shipper.username,
                "password": "StrongPass123!",  # pragma: allowlist secret
            },
            content_type="application/json",
        )
        assert shipper_res.status_code == 200
        assert shipper_res.json()["redirect_url"] == "/home/"

    def test_otp_login_allows_driver_with_tokens(self, client: Client):
        """Driver SMS OTP login succeeds on API endpoints with JWT tokens."""
        driver = UserFactory(
            username="driver_otp_allowed",
            phone_number="+919876543290",
            is_driver=True,
        )
        code = "654321"
        otp_service = get_send_otp_service()
        cache.set(
            otp_service.cache_key(str(driver.phone_number), namespace=OTP_NAMESPACE),
            otp_service.hash_code(code),
            timeout=300,
        )
        res = client.post(
            "/api/users/v1/auth/otp/sms/login/",
            data={"phone_number": str(driver.phone_number), "otp_code": code},
            content_type="application/json",
        )
        assert res.status_code == 200
        body = res.json()
        assert body["access"]
        assert body["refresh"]

    def test_login_view_redirects_authenticated_staff_to_admin(self, client: Client):
        """Authenticated staff visiting /login/ is redirected to /admin/."""
        staff = UserFactory(username="staff_login_redir", is_staff=True)
        client.force_login(staff)

        res = client.get("/login/")
        assert res.status_code == 302
        assert res.url == "/admin/"

    def test_home_view_access_by_role(self, client: Client):
        """Anonymous users redirect to /, shippers get 200, drivers get 403."""
        anon_res = client.get("/home/")
        assert anon_res.status_code == 302
        assert anon_res.url == "/?next=/home/"

        shipper = UserFactory(username="shipper_home_view", is_shipper=True)
        client.force_login(shipper)
        shipper_res = client.get("/home/")
        assert shipper_res.status_code == 200

        driver = UserFactory(username="driver_home_view", is_driver=True)
        client.force_login(driver)
        driver_res = client.get("/home/")
        assert driver_res.status_code == 403

    def test_landing_page_redirects_authenticated_users_by_role(self, client: Client):
        """Authenticated shipper redirects to /home/, staff to /admin/, driver gets 403."""
        shipper = UserFactory(username="shipper_root_redir", is_shipper=True)
        client.force_login(shipper)
        shipper_res = client.get("/")
        assert shipper_res.status_code == 302
        assert shipper_res.url == "/home/"

        staff = UserFactory(username="staff_root_redir", is_staff=True)
        client.force_login(staff)
        staff_res = client.get("/")
        assert staff_res.status_code == 302
        assert staff_res.url == "/admin/"

        driver = UserFactory(username="driver_root_block", is_driver=True)
        client.force_login(driver)
        driver_res = client.get("/")
        assert driver_res.status_code == 403
