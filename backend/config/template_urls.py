"""
Template URL configuration for the RideShare host project.

Extends core's UI template routes (``/login/``, ``/signup/``, ``/set-language/``, etc.)
with RideShare-specific template pages such as ``/home/``.
"""

from core.config.urls.template_urls import urlpatterns as core_template_urlpatterns
from django.urls import path

from apps.users.api.template_views import HomeView

urlpatterns = [
    *core_template_urlpatterns,
    path("home/", HomeView.as_view(), name="ui-home"),
]
