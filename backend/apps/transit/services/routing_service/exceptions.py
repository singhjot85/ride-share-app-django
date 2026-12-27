"""
Exceptions raised by the Transit routing service and its provider backends.
"""


class RoutingError(Exception):
    """
    Base exception for route lookup, slicing, and provider errors.
    """


class RoutingConfigurationError(RoutingError):
    """
    Raised when required routing backend configuration is missing or invalid.
    """


class RoutingProviderError(RoutingError):
    """
    Raised when the configured routing provider fails, times out, or returns invalid data.
    """

    def __init__(
        self,
        message: str = "",
        *,
        status_code: int | None = None,
        error_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class RouteNotFoundError(RoutingError):
    """
    Raised when the requested ``TransitRoute`` does not exist or has expired.
    """


class RouteMismatchError(RoutingError):
    """
    Raised when a route does not cover the requested origin and destination in order.
    """
