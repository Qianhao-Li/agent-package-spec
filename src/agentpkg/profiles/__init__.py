"""Adapters distributed with the reference implementation."""

from agentpkg.adapters import ProfileAdapterRegistry
from agentpkg.profiles.openclass_lesson import OpenClassLessonAdapter


def default_registry() -> ProfileAdapterRegistry:
    registry = ProfileAdapterRegistry()
    registry.register(OpenClassLessonAdapter())
    return registry


__all__ = ["OpenClassLessonAdapter", "default_registry"]
