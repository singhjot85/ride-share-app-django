"""
Class registries for Transit routing service parsers.
"""

from core.utils.registry.class_registry import ClassRegistry

openroute_parser_registry = ClassRegistry()

__all__ = [
    "openroute_parser_registry",
]
