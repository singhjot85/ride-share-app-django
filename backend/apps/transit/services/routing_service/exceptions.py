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


class RouteNotFoundError(RoutingError):
    """
    Raised when the requested ``TransitRoute`` does not exist or has expired.
    """


class RouteMismatchError(RoutingError):
    """
    Raised when a route does not cover the requested origin and destination in order.
    """
