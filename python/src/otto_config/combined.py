"""Merges several properties sources into one."""

from __future__ import annotations

from collections.abc import Sequence

from otto_config.domain import PROPERTIES_KIND, Properties
from otto_config.source import ChangeEvent, RawConfig, Source


class CombinedPropertiesSource(Source):
    """Merges several properties sources, force-reloading every child on each load.

    Mirrors Java's ``CombinedPropertySource``; used to combine per-ARN/per-path Secrets Manager,
    SSM and Vault sources. Later sources win on key collisions.
    """

    def __init__(self, sources: Sequence[Source]) -> None:
        super().__init__()
        self._sources = list(sources)

    @property
    def kind(self) -> str:
        return PROPERTIES_KIND

    def empty(self) -> RawConfig:
        return Properties.empty()

    def has_secrets(self) -> bool:
        return any(source.has_secrets() for source in self._sources)

    def on_changed(self, event: ChangeEvent) -> bool:
        # Every child must see the event, so no short-circuiting.
        results = [source.on_changed(event) for source in self._sources]
        return any(results)

    def load(self) -> RawConfig:
        combined: dict[str, str] = {}
        for source in self._sources:
            for key, value in source.get_or_load(True).values().items():
                if isinstance(value, str):
                    combined[key] = value
        return Properties(combined)
