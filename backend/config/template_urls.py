"""
Host UI template URL patterns.

# shortcut: workaround for core-common-django-apps template view gaps, remove after core bump
"""

from django.urls import path

from overrides.api.views import (
    LoginView,
    LogoutView,
    SetLanguageView,
    SignupView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="ui-login"),
    path("logout/", LogoutView.as_view(), name="ui-logout"),
    path("signup/", SignupView.as_view(), name="ui-signup"),
    path("register/", SignupView.as_view(), name="ui-register"),
    path("set-language/", SetLanguageView.as_view(), name="set-language"),
]
