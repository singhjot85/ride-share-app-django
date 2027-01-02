import os
from pathlib import Path

from core.config.settings.base import *  # noqa: F401
from core.libraries.app_resolver import resolve_apps

from .base_models import *  # noqa: F401, F403

# ------------------
#  Custom Settings
# ------------------
PROJECT_NAME = "rideshare"
PROJECT_LABEL = "Ride Share"

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # Path to /backend
APP_DIR = os.path.join(BASE_DIR, APP_NAME)  # Path to /backend/apps
DEV_SETUP_DIR = os.path.join(BASE_DIR, "setup")
PROJECT_TEMPLATES_DIR = BASE_DIR / "templates"
PROJECT_STATIC_DIR = BASE_DIR / "static"
PROJECT_MEDIA_DIR = BASE_DIR / "media"
MEDIA_ROOT = str(PROJECT_MEDIA_DIR)
MEDIA_URL = "/media/"
MAP_STYLE_URL = os.getenv(
    "MAP_STYLE_URL", "https://tiles.openfreemap.org/styles/liberty"
)
LOCAL_PHOTON_URL = os.getenv("LOCAL_PHOTON_URL", "/photon/")

# -------------------------------------------------------
#   Host Project Django Specifics
# -------------------------------------------------------
ROOT_URL_PATH = "apps.users.api.template_views.LandingPageView"
TEMPLATE_URLS = "config.template_urls"
API_TENANT_PATH = "config.api_urls"
API_PROTECTED_TENANT_PATH = "config.api_protected"
LANGUAGE_COOKIE_NAME = "rideshare_lang"
SUPPORTED_LANGUAGES = [
    ("en", "English"),
    ("hi", "हिन्दी"),
]
TEMPLATE_LABELS_FILES = {
    "book_template_label": os.path.join(BASE_DIR, "labels", "book_template_label.json"),
    "home_template_label": os.path.join(BASE_DIR, "labels", "home_template_label.json"),
    "users_template_label": os.path.join(
        BASE_DIR, "labels", "users_template_label.json"
    ),
}
CORE_USERS_SETTINGS = {
    "ENABLE_PASSWORD_LOGIN": True,
    "ENABLE_OTP_LOGIN": True,
    "ENABLE_SOCIAL_LOGIN": False,
    # Drivers sign in via mobile API endpoints; web portal views still block
    # drivers in apps.users.api.template_views.RideShareAuthDispatchMixin.
    "AUTH_REDIRECT_RESOLVER": "apps.users.utils.resolve_auth_redirect_url",
}
CORE_BILLING_SETTINGS = {
    "TEMPLATES_DIR": str(BASE_DIR / "fixtures_templates" / "billing_templates"),
}

# Resolve installed, shared, and tenant apps using the core app resolver
RESOLVED_APPS = resolve_apps(
    project_apps=[*PROJECT_APPS, "django.contrib.gis", "rest_framework_gis"],
    public_apps=[*DJANGO_TENANT_PUBLIC_APPS, "django.contrib.gis"],
    tenant_apps=[*DJANGO_TENANT_PRIVATE_APPS, "django.contrib.gis"],
    override_map=APP_OVERRIDE_MAP,
)

# Use PostGIS spatial backend underneath django-tenants
ORIGINAL_BACKEND = "django.contrib.gis.db.backends.postgis"

INSTALLED_APPS = RESOLVED_APPS.installed_apps
SHARED_APPS = RESOLVED_APPS.shared_apps
TENANT_APPS = RESOLVED_APPS.tenant_apps
DJANGO_TENANT_PUBLIC_APPS = SHARED_APPS
DJANGO_TENANT_PRIVATE_APPS = TENANT_APPS

PROJECT_MIGRATION_PATH = "db_migrations"
MIGRATION_MODULES = {
    "admin_settings": f"{PROJECT_MIGRATION_PATH}.admin_settings",
    "swappable_settings": f"{PROJECT_MIGRATION_PATH}.swappable_settings",
    "rules_engine": f"{PROJECT_MIGRATION_PATH}.rules_engine",
    "scheduling": f"{PROJECT_MIGRATION_PATH}.scheduling",
    "security": f"{PROJECT_MIGRATION_PATH}.security",
    "crm": f"{PROJECT_MIGRATION_PATH}.crm",
    "billing": f"{PROJECT_MIGRATION_PATH}.billing",
    "integrations": f"{PROJECT_MIGRATION_PATH}.integrations",
    "communications": f"{PROJECT_MIGRATION_PATH}.communications",
    "tenants": f"{PROJECT_MIGRATION_PATH}.tenants",
    "transit": f"{PROJECT_MIGRATION_PATH}.transit",
    "users": f"{PROJECT_MIGRATION_PATH}.users",
}

# -------------------------------------------------------
# Host Project Templates & Static Assets
# -------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
PRIVATE_DOCUMENT_ROOT = Path(
    os.getenv("PRIVATE_DOCUMENT_ROOT", str(PROJECT_DIR / "private_documents"))
)

if str(PROJECT_TEMPLATES_DIR) not in TEMPLATES[0]["DIRS"]:
    TEMPLATES[0]["DIRS"] = [str(PROJECT_TEMPLATES_DIR), *TEMPLATES[0]["DIRS"]]
if str(PROJECT_TEMPLATES_DIR) not in TEMPLATES[1]["DIRS"]:
    TEMPLATES[1]["DIRS"] = [str(PROJECT_TEMPLATES_DIR), *TEMPLATES[1]["DIRS"]]

if str(PROJECT_STATIC_DIR) not in STATICFILES_DIRS:
    STATICFILES_DIRS = [*STATICFILES_DIRS, str(PROJECT_STATIC_DIR)]
