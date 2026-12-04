"""Sources load raw configuration from a backend and cache the last-known-good value."""

from __future__ import annotations

import importlib
import logging
import re
import threading
from abc import abstractmethod
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

from otto_config.configuration import get_values
from otto_config.refreshable import Refreshable
from otto_config.registry import ListRegistry

if TYPE_CHECKING:
    from otto_config.context import Context

logger = logging.getLogger(__name__)

T = TypeVar("T")

SOURCES_ENABLED_KEY = "otto.config.sources.enabled"


class RawConfig(Protocol):
    """The data loaded by a :class:`Source` (e.g. ``Properties``, ``Toggles``)."""

    @property
    def kind(self) -> str:
        """Identifies the shape of this data; providers use it to select the sources to aggregate."""
        ...

    def values(self) -> dict[str, Any]: ...

    def is_empty(self) -> bool: ...


class ChangeEvent(Protocol):
    """A parsed notification describing an external configuration change."""

    @property
    def event_source(self) -> str: ...

    @property
    def detail_type(self) -> str: ...


class Source(Refreshable):
    """Loads a :class:`RawConfig` from a backend and caches the last-known-good value.

    Mirrors Java's abstract ``Source<T>``. Subclasses implement :meth:`load`, :meth:`empty` and
    :attr:`kind`, and may override :meth:`has_secrets`, :meth:`on_changed` and
    :attr:`pull_refresh_enabled`.
    """

    def __init__(self) -> None:
        self._cache_lock = threading.RLock()
        self._cache: RawConfig | None = None

    @property
    @abstractmethod
    def kind(self) -> str:
        """The kind of :class:`RawConfig` this source produces (``"properties"``, ``"toggles"``)."""

    @abstractmethod
    def load(self) -> RawConfig:
        """Fetch fresh data from the backend, without touching the cache.

        Implementations may return an empty value when nothing changed, and raise on failure.
        """

    @abstractmethod
    def empty(self) -> RawConfig:
        """Return the zero-value :class:`RawConfig` for this source's kind."""

    def has_secrets(self) -> bool:
        """Whether this source's properties are secret and excluded when secrets are excluded."""
        return False

    def on_changed(self, event: ChangeEvent) -> bool:
        """Handle a change event; return ``True`` if it pertains to this source."""
        return False

    @property
    def pull_refresh_enabled(self) -> bool:
        """Whether this source supports being refreshed by polling."""
        return True

    def get_or_load(self, force_reload: bool = False) -> RawConfig:
        """Return the cached value, reloading first if forced or if nothing usable is cached.

        Load errors are logged and swallowed, falling back to the last-known-good cache (or the
        empty value), mirroring Java's ``Source.getOrLoad``.
        """
        with self._cache_lock:
            if force_reload or self._cache is None or self._cache.is_empty():
                try:
                    value = self.load()
                except Exception:
                    logger.exception("error loading configuration from source %s", type(self).__name__)
                else:
                    if value is not None and not value.is_empty():
                        self._cache = value
            return self._cache if self._cache is not None else self.empty()

    def refresh(self) -> None:
        self.get_or_load(True)


_KEY_REPLACER = re.compile(r"[/_]")
_LEADING_DOTS = re.compile(r"^\.+")


def _normalize_aggregate_key(key: str) -> str:
    return _LEADING_DOTS.sub("", _KEY_REPLACER.sub(".", key))


def aggregate(
    sources: Iterable[Source],
    transform: Callable[[Any], T],
    normalize_keys: bool,
    force_reload: bool,
    exclude_secrets: bool,
) -> dict[str, T]:
    """Merge the values of ``sources`` into one map, converting each value via ``transform``.

    Earlier sources win on key collisions. With ``normalize_keys`` every key is also made
    available with ``/`` and ``_`` replaced by ``.`` and leading dots stripped. Mirrors Java's
    ``SourceAggregator.aggregate``.
    """
    result: dict[str, T] = {}

    for source in sources:
        raw = source.get_or_load(force_reload)
        for key, value in raw.values().items():
            if key in result:
                continue
            if exclude_secrets and source.has_secrets():
                continue

            transformed = transform(value)
            result[key] = transformed

            if normalize_keys:
                normalized = _normalize_aggregate_key(key)
                if normalized != key and normalized not in result:
                    result[normalized] = transformed

    return result


class SourceRegistry(ListRegistry[Source]):
    """The sources registered for a :class:`~otto_config.context.Context`."""

    def __init__(self, sources: list[Source] | None = None) -> None:
        super().__init__(sources)

    def filter_by_kind(self, kinds: Iterable[str]) -> list[Source]:
        wanted = set(kinds)
        return [source for source in self.values() if source.kind in wanted]


SourceFactory = Callable[["Context"], Source]

_factories_lock = threading.RLock()
_factories: dict[str, list[SourceFactory]] = {}

# Built-in source ids and the module that registers them on import. Modules are imported lazily
# so that optional dependencies (e.g. hvac for Vault) are only needed for enabled sources.
_BUILTIN_SOURCE_MODULES = {
    "aws.appconfig.properties": "otto_config.sources.appconfig",
    "aws.appconfig.toggles": "otto_config.sources.appconfig",
    "aws.s3.toggles": "otto_config.sources.s3_toggles",
    "aws.secrets": "otto_config.sources.secrets_manager",
    "aws.ssm": "otto_config.sources.ssm",
    "hashicorp.vault": "otto_config.sources.vault",
}


def register_source_factory(source_id: str, factory: SourceFactory) -> None:
    """Register a factory for ``source_id`` (the value used in ``otto.config.sources.enabled``).

    This is the Python counterpart of Java's ``@SourceCreator`` discovery; use it to plug in
    custom sources.
    """
    with _factories_lock:
        _factories.setdefault(source_id, []).append(factory)


def source_factory(source_id: str) -> Callable[[SourceFactory], SourceFactory]:
    """Decorator form of :func:`register_source_factory`."""

    def decorator(factory: SourceFactory) -> SourceFactory:
        register_source_factory(source_id, factory)
        return factory

    return decorator


def discover_sources(ctx: Context) -> list[Source]:
    """Build the sources enabled via ``otto.config.sources.enabled``, in declaration order."""
    sources: list[Source] = []
    for source_id in get_values(ctx.configuration, SOURCES_ENABLED_KEY):
        module = _BUILTIN_SOURCE_MODULES.get(source_id)
        if module is not None:
            importlib.import_module(module)
        with _factories_lock:
            factories = list(_factories.get(source_id, []))
        for factory in factories:
            try:
                sources.append(factory(ctx))
            except Exception as e:
                raise RuntimeError(f"creating source {source_id!r}: {e}") from e
    return sources
