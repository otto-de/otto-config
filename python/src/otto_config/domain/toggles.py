"""Named boolean feature flags."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

TOGGLES_KIND = "toggles"


class Toggles:
    """A set of named boolean feature flags (AppConfig feature flags, S3 markers, files)."""

    kind = TOGGLES_KIND

    def __init__(self, values: Mapping[str, bool] | None = None) -> None:
        self._properties: dict[str, bool] = dict(values or {})

    @classmethod
    def empty(cls) -> Toggles:
        return cls()

    @classmethod
    def from_json(cls, data: str | bytes) -> Toggles:
        """Parse the AWS AppConfig feature-flag shape: ``{"toggleName": {"enabled": true}}``."""
        return cls.from_obj(json.loads(data))

    @classmethod
    def from_obj(cls, raw: Any) -> Toggles:
        if not isinstance(raw, dict):
            raise ValueError(f"expected a JSON object of toggles, got {type(raw).__name__}")
        properties: dict[str, bool] = {}
        for key, value in raw.items():
            if not isinstance(value, dict):
                raise ValueError(f"toggle {key!r}: expected an object, got {type(value).__name__}")
            enabled = value.get("enabled")
            if isinstance(enabled, bool):
                properties[key] = enabled
        return cls(properties)

    def bool_values(self) -> dict[str, bool]:
        return dict(self._properties)

    def values(self) -> dict[str, Any]:
        return dict(self._properties)

    def is_empty(self) -> bool:
        return not self._properties

    def to_json(self) -> str:
        return json.dumps({key: {"enabled": value} for key, value in self._properties.items()})

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Toggles) and self._properties == other._properties

    def __repr__(self) -> str:
        return f"Toggles({self._properties!r})"
