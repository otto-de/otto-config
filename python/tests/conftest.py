from __future__ import annotations

from typing import Any

import pytest

from otto_config import Cache, Context, Source
from otto_config.domain import Properties, Toggles
from otto_config.source import RawConfig


class StubSource(Source):
    """A source serving fixed values, counting loads and optionally failing."""

    def __init__(
        self,
        values: dict[str, Any] | None = None,
        kind: str = "properties",
        secrets: bool = False,
        fail: bool = False,
    ) -> None:
        super().__init__()
        self.values = values or {}
        self._kind = kind
        self._secrets = secrets
        self.fail = fail
        self.loads = 0

    @property
    def kind(self) -> str:
        return self._kind

    def has_secrets(self) -> bool:
        return self._secrets

    def empty(self) -> RawConfig:
        return Properties.empty() if self._kind == "properties" else Toggles.empty()

    def load(self) -> RawConfig:
        self.loads += 1
        if self.fail:
            raise RuntimeError("backend down")
        return Properties(self.values) if self._kind == "properties" else Toggles(self.values)


@pytest.fixture
def ctx() -> Context:
    return Context("my-app", profile="production")


def bootstrap(**entries: str) -> Cache[str]:
    """Bootstrap configuration; keys use ``__`` for ``.`` (e.g. ``otto__config__sources__enabled``)."""
    return Cache({key.replace("__", "."): value for key, value in entries.items()})
