"""Registries that cascade refreshes to providers and properties."""

from __future__ import annotations

from typing import Any

from otto_config.refreshable import Refreshable
from otto_config.registry import ListRegistry, MapRegistry


class PropertyRegistry(MapRegistry[str, Any], Refreshable):
    """Named properties (``RefreshableProperty``, ``RefreshablePropertyVersion``, binders, ...).

    Refreshes cascade to every registered value that is :class:`Refreshable`. Mirrors Java's
    ``PropertyRegistry``.
    """

    def refresh(self) -> None:
        for value in self.values():
            if isinstance(value, Refreshable):
                value.refresh()

    def refresh_in_place(self) -> None:
        for value in self.values():
            if isinstance(value, Refreshable):
                value.refresh_in_place()


class ProviderRegistry(ListRegistry[Refreshable], Refreshable):
    """All registered providers; refreshes cascade to every one. Mirrors Java's ``ProviderRegistry``."""

    def refresh(self) -> None:
        for provider in self.values():
            provider.refresh()

    def refresh_in_place(self) -> None:
        for provider in self.values():
            provider.refresh_in_place()
