import base64
import os
from pathlib import Path

from core.config.settings.test import *  # noqa: F401, F403

from config.settings.base import (  # noqa: F401
    API_PROTECTED_TENANT_PATH,
    API_TENANT_PATH,
    APP_DIR,
    BASE_DIR,
    CORE_USERS_SETTINGS,
    DEV_SETUP_DIR,
    DJANGO_TENANT_PRIVATE_APPS,
    DJANGO_TENANT_PUBLIC_APPS,
    INSTALLED_APPS,
    LANGUAGE_COOKIE_NAME,
    LOCAL_PHOTON_SERVER_URL,
    LOCAL_PHOTON_URL,
    MAP_STYLE_URL,
    MEDIA_ROOT,
    MEDIA_URL,
    MIGRATION_MODULES,
    ORIGINAL_BACKEND,
    PROJECT_LABEL,
    PROJECT_MEDIA_DIR,
    PROJECT_NAME,
    PROJECT_STATIC_DIR,
    PROJECT_TEMPLATES_DIR,
    ROOT_URL_PATH,
    SHARED_APPS,
    STATICFILES_DIRS,
    SUPPORTED_LANGUAGES,
    TEMPLATE_LABELS_FILES,
    TEMPLATE_URLS,
    TEMPLATES,
    TENANT_APPS,
)
from config.settings.base_models import *  # noqa: F401, F403

TENANT_SCHEMA_NAME = "test_schema"

PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
PRIVATE_DOCUMENT_ROOT = Path(
    os.getenv("PRIVATE_DOCUMENT_ROOT", str(PROJECT_DIR / "private_documents"))
)

_TEST_KEK_ID = "test-v1"
_TEST_KEK = base64.b64encode(b"0" * 32).decode("ascii")

CORE_SECURITY_SETTINGS = {
    "DEFAULT_ALGORITHM": "fernet",
    "KEY_PROVIDER": "ENV",
    "ACTIVE_KEK_ID": _TEST_KEK_ID,
    "ENV_KEKS": {
        _TEST_KEK_ID: _TEST_KEK,
    },
}
