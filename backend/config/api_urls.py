"""
Tenant API URL configuration for LoadShare.
"""

from core.config.health import HealthCheckView
from core.config.urls.api.api_path_mapping import core_tenant_url_mapping
from core.utils.urls import resolve_and_build_paths
from django.urls import path

host_api_url_mapping = (
    *core_tenant_url_mapping,
    ("apps.transit.api.urls", "transit"),
)

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    *resolve_and_build_paths(host_api_url_mapping),
]
