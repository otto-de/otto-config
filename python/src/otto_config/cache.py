"""Thread-safe, mutable :class:`~otto_config.configuration.Configuration` implementation."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import Generic

from otto_config.configuration import T
from otto_config.normalizer import generate_variants


class Cache(Generic[T]):
    """A thread-safe, mutable configuration.

    Mirrors Java's ``ConfigurationCache<T>``: exact-match lookups fall back to relaxed-binding
    name variants (camelCase, kebab-case, snake_case, ...) so that keys can be read regardless of
    the naming convention used to set them. :meth:`set_properties` swaps the content atomically,
    so concurrent readers never observe a half-filled cache.
    """

    def __init__(self, properties: Mapping[str, T] | None = None) -> None:
        self._lock = threading.Lock()
        self._properties: dict[str, T] = dict(properties or {})

    def get_value(self, key: str) -> T | None:
        properties = self._properties
        if key in properties:
            return properties[key]
        for variant in generate_variants(key):
            if variant in properties:
                return properties[variant]
        return None

    def get_value_or(self, key: str, default: T) -> T:
        value = self.get_value(key)
        return default if value is None else value

    def properties(self) -> dict[str, T]:
        return dict(self._properties)

    def set_properties(self, values: Mapping[str, T]) -> None:
        snapshot = dict(values)
        with self._lock:
            self._properties = snapshot

    def property_names(self) -> list[str]:
        return list(self._properties)

    def contains_key(self, key: str) -> bool:
        return self.get_value(key) is not None

    def is_empty(self) -> bool:
        return not self._properties
