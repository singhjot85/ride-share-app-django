"""
Protected API URL configuration for LoadShare.
"""

from core.config.urls.api.api_path_mapping import core_tenant_url_mapping
from core.utils.urls import resolve_and_build_paths

host_protected_url_mapping = (
    *core_tenant_url_mapping,
    ("apps.transit.api.urls", "transit/v1"),
)

urlpatterns = resolve_and_build_paths(host_protected_url_mapping)
