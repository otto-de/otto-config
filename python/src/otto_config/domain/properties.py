"""Flat, string-valued configuration section."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from otto_config.jsonutil import loads_preserving_numbers

PROPERTIES_KIND = "properties"


class Properties:
    """A flat, string-valued configuration section (AppConfig, Secrets Manager, SSM, Vault, files)."""

    kind = PROPERTIES_KIND

    def __init__(self, values: Mapping[str, str] | None = None) -> None:
        self._properties: dict[str, str] = dict(values or {})

    @classmethod
    def empty(cls) -> Properties:
        return cls()

    @classmethod
    def from_json(cls, data: str | bytes) -> Properties:
        """Parse a flat JSON object of scalar values, e.g. ``{"myKey": "myValue", "port": 8080}``.

        Numbers and booleans are coerced to their JSON text form (as Jackson does for Java's
        ``Map<String, String>``), ``null`` entries are skipped, and nested objects or arrays are
        rejected with a :class:`ValueError`.
        """
        return cls.from_obj(loads_preserving_numbers(data))

    @classmethod
    def from_obj(cls, raw: Any) -> Properties:
        if not isinstance(raw, dict):
            raise ValueError(f"expected a JSON object of properties, got {type(raw).__name__}")
        properties: dict[str, str] = {}
        for key, value in raw.items():
            if value is None:
                continue
            if isinstance(value, bool):
                properties[key] = "true" if value else "false"
            elif isinstance(value, str):
                properties[key] = value
            else:
                raise ValueError(f"property {key!r}: expected a scalar value, got {type(value).__name__}")
        return cls(properties)

    def string_values(self) -> dict[str, str]:
        return dict(self._properties)

    def values(self) -> dict[str, Any]:
        return dict(self._properties)

    def is_empty(self) -> bool:
        return not self._properties

    def to_json(self) -> str:
        return json.dumps(self._properties)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Properties) and self._properties == other._properties

    def __repr__(self) -> str:
        return f"Properties({sorted(self._properties)!r})"
