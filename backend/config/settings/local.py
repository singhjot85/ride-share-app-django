from core.config.settings.local import *  # noqa: F401

from config.settings.base import *  # noqa: F401

if DEBUG is True:
    ALLOWED_HOSTS = ["*"]

MEDIA_ROOT = str(PROJECT_MEDIA_DIR)
MEDIA_URL = "/media/"

STORAGES = {
    **STORAGES,
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

DISABLE_SENSITIVE_CONTENT_FILTER = True

# -----------------------------
#   Local Middlewares
# -----------------------------
MIDDLEWARE = [
    "core.config.middlewares.request_logging.RequestLoggingMiddleware",
    *MIDDLEWARE,
]
