"""
Abstract base class for routing provider response parsers.
"""

from __future__ import annotations

import abc
from typing import Any


class BaseRouteParser(abc.ABC):
    """
    Abstract interface for parsing raw provider responses into route dicts.
    """

    profile: str = ""

    @abc.abstractmethod
    def parse(
        self,
        payload: dict[str, object],
        provider_name: str,
    ) -> list[dict[str, Any]]:
        """
        Parse and validate a raw provider response payload into route dictionaries.

        Args:
            payload (dict[str, object]): Decoded JSON response body from the provider.
            provider_name (str): Provider identifier stamped onto each parsed dict.

        Returns:
            list[dict[str, Any]]: Normalized route dicts containing ``path``,
                ``distance_m``, ``duration_s``, and ``provider``.
        """
        raise NotImplementedError
