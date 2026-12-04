"""Read-only configuration views with relaxed-binding lookups.

Mirrors Java's ``Configuration<T>`` interface and its helper methods.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Generic, Protocol, TypeVar, runtime_checkable

T = TypeVar("T")

_INT_PATTERN = re.compile(r"[+-]?[0-9]+")


def to_string(value: object) -> str:
    """Return the string form of ``value``; booleans render as ``true``/``false``."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def split_list(value: str) -> list[str]:
    """Split on commas, trim each segment and drop empty ones."""
    return [part for part in (p.strip() for p in value.split(",")) if part]


@runtime_checkable
class Configuration(Protocol[T]):
    """A read-only view over a set of configuration values of type ``T``."""

    def get_value(self, key: str) -> T | None:
        """Return the value for ``key``, or ``None`` if it is not present."""
        ...

    def get_value_or(self, key: str, default: T) -> T:
        """Return the value for ``key``, or ``default`` if it is not present."""
        ...

    def properties(self) -> dict[str, T]:
        """Return all key/value pairs as a copy."""
        ...

    def contains_key(self, key: str) -> bool: ...

    def is_empty(self) -> bool: ...


def get_value_as_string(config: Configuration[Any], key: str) -> str | None:
    """Return the string form of the value for ``key``, or ``None`` if missing."""
    value = config.get_value(key)
    if value is None:
        return None
    return to_string(value)


def get_value_as_string_or(config: Configuration[Any], key: str, default: str) -> str:
    value = get_value_as_string(config, key)
    return default if value is None else value


def get_value_as_int(config: Configuration[Any], key: str, default: int) -> int:
    """Parse the value for ``key`` as an int, returning ``default`` if missing or unparseable.

    Java's ``getValueAsInt`` throws a ``NumberFormatException`` on an unparseable value instead.
    """
    value = get_value_as_string(config, key)
    if value is None or not _INT_PATTERN.fullmatch(value):
        return default
    return int(value)


def get_value_as_bool(config: Configuration[Any], key: str, default: bool) -> bool:
    """Return ``True`` only when the value equals ``"true"`` (case-insensitive).

    Mirrors Java's ``Boolean.parseBoolean``: values such as ``"1"``, ``"yes"`` or ``"on"`` are
    ``False``. ``default`` applies only when the key is missing.
    """
    value = get_value_as_string(config, key)
    if value is None:
        return default
    return value.lower() == "true"


def get_values(config: Configuration[Any], key: str) -> list[str]:
    """Split the comma-separated value for ``key`` into a trimmed list (empty if missing)."""
    value = get_value_as_string(config, key)
    if value is None:
        return []
    return split_list(value)


class ConfigurationOverride(Generic[T]):
    """Decorates a :class:`Configuration`, letting selected keys be overridden."""

    def __init__(self, delegate: Configuration[T], overrides: Mapping[str, T]) -> None:
        self._delegate = delegate
        self._overrides = dict(overrides)

    def get_value(self, key: str) -> T | None:
        if key in self._overrides:
            return self._overrides[key]
        return self._delegate.get_value(key)

    def get_value_or(self, key: str, default: T) -> T:
        value = self.get_value(key)
        return default if value is None else value

    def properties(self) -> dict[str, T]:
        merged = self._delegate.properties()
        merged.update(self._overrides)
        return merged

    def contains_key(self, key: str) -> bool:
        return self.get_value(key) is not None

    def is_empty(self) -> bool:
        return not self._overrides and self._delegate.is_empty()


def with_overrides(config: Configuration[T], overrides: Mapping[str, T]) -> ConfigurationOverride[T]:
    """Return a configuration that serves ``overrides`` first and falls back to ``config``."""
    return ConfigurationOverride(config, overrides)
