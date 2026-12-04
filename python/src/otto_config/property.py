"""Value holders that track a configuration key."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Generic, TypeVar

from otto_config.configuration import Configuration, get_values
from otto_config.convert import V, get_value_by_type
from otto_config.refreshable import Refreshable

if TYPE_CHECKING:
    from otto_config.context import Context

T = TypeVar("T")


class Property(Generic[T]):
    """A simple, thread-safe value holder. Mirrors Java's ``Property<T>``."""

    def __init__(self, value: T | None = None) -> None:
        self._lock = threading.Lock()
        self._value = value

    @property
    def value(self) -> T | None:
        with self._lock:
            return self._value

    def is_empty(self) -> bool:
        """Whether the property holds no value (the configuration lookup found nothing)."""
        return self.value is None

    def _set_value(self, value: T | None) -> None:
        with self._lock:
            self._value = value


class RefreshableProperty(Property[V], Refreshable):
    """A :class:`Property` that reloads its value from a configuration on :meth:`refresh`.

    ``type_`` is the target type (``str``, ``int``, ``float`` or ``bool``); values that cannot be
    converted leave the property empty. Mirrors Java's ``RefreshableProperty<T>``.
    """

    def __init__(self, key: str, configuration: Configuration[str], type_: type[V]) -> None:
        super().__init__()
        self._key = key
        self._configuration = configuration
        self._type: type[V] = type_
        self.refresh()

    @property
    def key(self) -> str:
        return self._key

    def refresh(self) -> None:
        self._set_value(get_value_by_type(self._configuration, self._key, self._type))


def register_refreshable_property(ctx: Context, key: str, type_: type[V] = str) -> RefreshableProperty[V]:  # type: ignore[assignment]
    """Return the property registered under ``key`` in ``ctx``, creating it if absent.

    Mirrors Java's ``RefreshableProperty.register``.
    """
    created = ctx.property_registry.register_if_absent(
        key, lambda: RefreshableProperty(key, ctx.configuration, type_)
    )
    if not isinstance(created, RefreshableProperty):
        raise TypeError(
            f"property registry entry {key!r} is a {type(created).__name__}, not a RefreshableProperty"
        )
    return created


class PropertyVersion:
    """An ordered snapshot of a key's known values, most recent first: ``[current, previous, ...]``."""

    def __init__(self, versions: list[str] | None = None) -> None:
        self._lock = threading.Lock()
        self._versions = list(versions or [])

    def versions(self) -> list[str]:
        with self._lock:
            return list(self._versions)

    @property
    def current(self) -> str | None:
        versions = self.versions()
        return versions[0] if versions else None

    @property
    def previous(self) -> str | None:
        versions = self.versions()
        return versions[1] if len(versions) > 1 else None

    def is_empty(self) -> bool:
        return not self.versions()

    def _set_versions(self, versions: list[str]) -> None:
        with self._lock:
            self._versions = list(versions)


class RefreshablePropertyVersion(PropertyVersion, Refreshable):
    """A :class:`PropertyVersion` that reloads the comma-separated versions stored under ``key``."""

    def __init__(self, key: str, configuration: Configuration[str]) -> None:
        super().__init__()
        self._key = key
        self._configuration = configuration
        self.refresh()

    @property
    def key(self) -> str:
        return self._key

    def refresh(self) -> None:
        self._set_versions(get_values(self._configuration, self._key))


def register_refreshable_property_version(ctx: Context, key: str) -> RefreshablePropertyVersion:
    """Return the property version registered under ``key`` in ``ctx``, creating it if absent."""
    created = ctx.property_registry.register_if_absent(
        key, lambda: RefreshablePropertyVersion(key, ctx.configuration)
    )
    if not isinstance(created, RefreshablePropertyVersion):
        raise TypeError(
            f"property registry entry {key!r} is a {type(created).__name__}, not a RefreshablePropertyVersion"
        )
    return created
