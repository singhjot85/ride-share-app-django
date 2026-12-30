import os
import shutil

import pytest
from core.apps.security import get_security_key_model
from core.apps.security.constants import KeyStatus
from core.apps.security.factories import SecurityKeyFactory
from core.tests.conftest import (  # noqa: F401
    auth,
    other_tenant_client,
    public_schema,
    run_on_commit,
    second_tenant,
    tenant_client,
    tenant_host,
    tenant_schema,
)
from django.conf import settings
from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_domain_model,
    get_tenant_model,
    schema_context,
)

from apps.users.factories import UserFactory

tenant_schema_name = getattr(settings, "TENANT_SCHEMA_NAME", "test_schema")


@pytest.fixture(scope="session", autouse=True)
def provision_test_tenant(django_db_setup, django_db_blocker):
    """
    Session-scoped tenant setup: provision test tenant and localhost/testserver/test.localhost domains
    after ``django_db_setup`` creates and migrates the isolated test database.
    """
    Tenant = get_tenant_model()
    Domain = get_tenant_domain_model()

    with django_db_blocker.unblock():
        with schema_context(get_public_schema_name()):
            tenant, _ = Tenant.objects.get_or_create(
                schema_name=tenant_schema_name,
                defaults={
                    "label": " ".join(tenant_schema_name.split("_")).title(),
                    "is_active": True,
                    "status": "ready",
                },
            )
            if tenant.status != "ready":
                tenant.status = "ready"
                tenant.save(update_fields=["status"])
            Domain.objects.update_or_create(
                domain="localhost",
                defaults={"tenant": tenant, "is_primary": True},
            )
            Domain.objects.update_or_create(
                domain="testserver",
                defaults={"tenant": tenant, "is_primary": False},
            )
            Domain.objects.update_or_create(
                domain=tenant_host,
                defaults={"tenant": tenant, "is_primary": False},
            )
            tenant.create_schema(check_if_exists=True, sync_schema=True, verbosity=0)


@pytest.fixture(autouse=True)
def active_security_key(request, tenant_schema):  # noqa: F811
    """Ensure an active primary SecurityKey exists in the test tenant schema."""
    if "django_db" not in request.keywords and "db" not in request.fixturenames:
        return None
    path_parts = request.path.parts
    if "security" in path_parts or request.path.name == "test_security_lifecycle.py":
        return None
    # shortcut: ensure db fixture is active before querying when db comes transitively
    request.getfixturevalue("db")
    SecurityKey = get_security_key_model()
    existing = SecurityKey.objects.filter(
        status=KeyStatus.ACTIVE, is_primary=True
    ).first()
    if existing is not None:
        return existing
    return SecurityKeyFactory()


@pytest.fixture
def user(db):
    """A host user in the test tenant's schema."""
    return UserFactory()


@pytest.fixture(autouse=True)
def cleanup_media():
    """
    Ensure files uploaded to storage during tests in the tenant schema are deleted after each test.
    """
    yield
    media_root = getattr(settings, "MEDIA_ROOT", None)
    if media_root:
        test_media_dir = os.path.join(media_root, tenant_schema_name)
        if os.path.exists(test_media_dir):
            shutil.rmtree(test_media_dir, ignore_errors=True)
