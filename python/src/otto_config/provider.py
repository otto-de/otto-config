"""Providers aggregate values from the sources registered on a context."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any

from otto_config.cache import Cache
from otto_config.configuration import T, to_string
from otto_config.domain import PROPERTIES_KIND, TOGGLES_KIND
from otto_config.refreshable import Refreshable
from otto_config.source import Source, aggregate

if TYPE_CHECKING:
    from otto_config.context import Context


class Provider(Cache[T], Refreshable):
    """Aggregates a filtered subset of a context's sources into a cache.

    Sources are selected by kind and each raw value is converted via ``value_transformer``.
    Mirrors Java's abstract ``Provider<T>``. The provider registers itself with the context's
    provider registry, so context-wide refreshes reach it, and performs an initial refresh.
    """

    def __init__(
        self,
        ctx: Context,
        sources: Iterable[Source],
        filter_kinds: Iterable[str],
        value_transformer: Callable[[Any], T],
        normalize_keys: bool,
    ) -> None:
        super().__init__()
        self._ctx = ctx
        self._value_transformer = value_transformer
        self._filter_kinds = list(filter_kinds)
        self._normalize_keys = normalize_keys

        ctx.provider_registry.register(self)
        for source in sources:
            ctx.source_registry.register(source)

        self.refresh()

    @property
    def context(self) -> Context:
        return self._ctx

    def add_source(self, source: Source) -> None:
        """Register ``source`` with the context and refresh."""
        self._ctx.source_registry.register(source)
        self.refresh()

    def as_map(self) -> dict[str, Any]:
        return dict(self.properties())

    def refresh(self) -> None:
        """Force-reload the matching sources and re-aggregate."""
        self._aggregate(force_reload=True)

    def refresh_in_place(self) -> None:
        """Re-aggregate from the matching sources' current caches without forcing a reload."""
        self._aggregate(force_reload=False)

    def _aggregate(self, force_reload: bool) -> None:
        sources = self._ctx.source_registry.filter_by_kind(self._filter_kinds)
        self.set_properties(
            aggregate(
                sources,
                self._value_transformer,
                self._normalize_keys,
                force_reload,
                self._ctx.exclude_secrets,
            )
        )


class ConfigurationProvider(Provider[str]):
    """The main entry point of the library.

    Aggregates only ``properties`` and ``toggles`` sources, converts values to strings (booleans
    become ``"true"``/``"false"``) and applies relaxed-binding key normalization. Mirrors Java's
    ``ConfigurationProvider``.
    """

    def __init__(self, ctx: Context, *sources: Source) -> None:
        super().__init__(ctx, sources, (PROPERTIES_KIND, TOGGLES_KIND), to_string, True)
