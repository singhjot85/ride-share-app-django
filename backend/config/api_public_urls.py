"""
Public API URL configuration for LoadShare.

TODO: Remove this host override once core-common-django-apps exposes ``/api/health/``.
"""

from core.config.urls.api.api_path_mapping import core_public_url_mapping
from core.utils.urls import resolve_and_build_paths
from django.urls import path

from config.health import HealthCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    *resolve_and_build_paths(core_public_url_mapping),
]
