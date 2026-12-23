"""
Reusable HTTP request mixin for external provider backends.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import requests

if TYPE_CHECKING:
    from collections.abc import Mapping


# TODO: Liftoff to core (core.services.backends.http.HttpBackendMixin) once
# multiple host or core services share HTTP provider backends.
class HttpBackendMixin:
    """
    Provide reusable ``requests``-based HTTP helpers with overridable hooks.

    Accepts common connection defaults on ``__init__`` and merges per-call
    overrides through ``get_base_url``, ``get_headers``, and ``get_timeout``.
    Subclasses can override those hooks to inject auth tokens or custom headers
    without rewriting request dispatch logic.
    """

    base_url: str = ""
    default_headers: Mapping[str, str] | None = None
    timeout_s: int = 10

    def __init__(
        self,
        *args: Any,
        base_url: str | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: int | None = None,
        **kwargs: Any,
    ) -> None:
        """
        Store common HTTP defaults for subsequent ``get`` / ``post`` calls.

        Args:
            base_url (str, optional): Root URL prepended to relative paths.
            headers (Mapping[str, str], optional): Default headers merged into
                every request via ``get_headers``.
            timeout_s (int, optional): Default timeout in seconds.
        """
        super().__init__(*args, **kwargs)
        self._base_url = base_url if base_url is not None else self.base_url
        self._default_headers: dict[str, str] = dict(self.default_headers or {})
        if headers:
            self._default_headers.update(headers)
        self._timeout_s = timeout_s if timeout_s is not None else self.timeout_s

    def get_base_url(self) -> str:
        """
        Return the normalized base URL without a trailing slash.
        """
        return (self._base_url or "").rstrip("/")

    def get_headers(
        self, extra_headers: Mapping[str, str] | None = None
    ) -> dict[str, str]:
        """
        Return request headers merged with any per-call ``extra_headers``.
        """
        merged = dict(self._default_headers)
        if extra_headers:
            merged.update(extra_headers)
        return merged

    def get_timeout(self, timeout_s: int | None = None) -> int:
        """
        Return the effective request timeout in seconds.
        """
        return timeout_s if timeout_s is not None else self._timeout_s

    def build_url(self, path: str) -> str:
        """
        Combine ``get_base_url()`` with ``path`` (returning ``path`` if absolute).
        """
        if path.startswith(("http://", "https://")):
            return path
        base = self.get_base_url()
        rel = path.lstrip("/")
        return f"{base}/{rel}" if base else path

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: int | None = None,
    ) -> requests.Response:
        """
        Execute an HTTP request through ``requests.request`` using backend hooks.

        Side effects:
            Performs an outbound network call to the resolved URL.
        """
        url = self.build_url(path)
        return requests.request(
            method=method.upper(),
            url=url,
            params=params,
            json=json_body,
            headers=self.get_headers(headers),
            timeout=self.get_timeout(timeout_s),
        )

    def get(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: int | None = None,
    ) -> requests.Response:
        """
        Send an HTTP GET request using backend hooks.
        """
        return self.request(
            "GET",
            path,
            params=params,
            headers=headers,
            timeout_s=timeout_s,
        )

    def post(
        self,
        path: str,
        *,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        timeout_s: int | None = None,
    ) -> requests.Response:
        """
        Send an HTTP POST request using backend hooks.
        """
        return self.request(
            "POST",
            path,
            params=params,
            json_body=json_body,
            headers=headers,
            timeout_s=timeout_s,
        )
