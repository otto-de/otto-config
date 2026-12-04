"""Thread-safe list and map registries."""

from __future__ import annotations

import threading
from collections.abc import Callable, Hashable
from typing import Generic, TypeVar

T = TypeVar("T")
K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class ListRegistry(Generic[T]):
    """A thread-safe, ordered list of values. Mirrors Java's ``ListRegistry<T>``."""

    def __init__(self, values: list[T] | None = None) -> None:
        self._lock = threading.RLock()
        self._values: list[T] = list(values or [])

    def register(self, value: T) -> None:
        with self._lock:
            self._values.append(value)

    def values(self) -> list[T]:
        """Return a snapshot copy of all registered values."""
        with self._lock:
            return list(self._values)

    def clear(self) -> None:
        with self._lock:
            self._values.clear()


class MapRegistry(Generic[K, V]):
    """A thread-safe map of keyed values. Mirrors Java's ``MapRegistry<K, V>``."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._values: dict[K, V] = {}

    def register(self, key: K, value: V) -> None:
        """Store ``value`` under ``key``, overwriting any existing entry."""
        with self._lock:
            self._values[key] = value

    def register_if_absent(self, key: K, create: Callable[[], V]) -> V:
        """Return the existing value for ``key``, or create, store and return a new one."""
        with self._lock:
            if key in self._values:
                return self._values[key]
            value = create()
            self._values[key] = value
            return value

    def unregister(self, key: K) -> None:
        with self._lock:
            self._values.pop(key, None)

    def contains(self, key: K) -> bool:
        with self._lock:
            return key in self._values

    def get(self, key: K) -> V | None:
        with self._lock:
            return self._values.get(key)

    def values(self) -> list[V]:
        """Return a snapshot copy of all registered values."""
        with self._lock:
            return list(self._values.values())

    def clear(self) -> None:
        with self._lock:
            self._values.clear()
