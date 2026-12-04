"""Typed value lookup, mirroring Java's ``Configuration.getValueByType``."""

from __future__ import annotations

import re
from typing import TypeVar

from otto_config.configuration import Configuration

V = TypeVar("V", str, int, float, bool)

_INT_PATTERN = re.compile(r"[+-]?[0-9]+")
_FLOAT_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[+-]?(?:inf|infinity|nan)", re.IGNORECASE
)
_TRUE_VALUES = frozenset({"1", "t", "true"})
_FALSE_VALUES = frozenset({"0", "f", "false"})


def parse_bool(value: str) -> bool | None:
    """Parse ``1``/``t``/``true``/``0``/``f``/``false`` (case-insensitive); ``None`` otherwise."""
    lowered = value.lower()
    if lowered in _TRUE_VALUES:
        return True
    if lowered in _FALSE_VALUES:
        return False
    return None


def convert_value(value: str, target: type[V]) -> V | None:
    """Convert ``value`` to ``target`` (``str``, ``int``, ``float`` or ``bool``).

    Returns ``None`` when the value cannot be parsed or ``target`` is unsupported.
    """
    result: object
    if target is str:
        result = value
    elif target is bool:
        result = parse_bool(value)
    elif target is int:
        result = int(value) if _INT_PATTERN.fullmatch(value) else None
    elif target is float:
        result = float(value) if _FLOAT_PATTERN.fullmatch(value) else None
    else:
        return None
    return result  # type: ignore[return-value]


def get_value_by_type(config: Configuration[str], key: str, target: type[V]) -> V | None:
    """Look up ``key`` and convert the stored string to ``target``.

    Returns ``None`` if the key is missing or the value cannot be converted; unlike Java, failures
    are reported via the return value instead of an exception.
    """
    value = config.get_value(key)
    if value is None:
        return None
    return convert_value(value, target)
