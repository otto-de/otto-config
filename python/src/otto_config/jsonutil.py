"""JSON helpers."""

from __future__ import annotations

import json
from typing import Any


def _keep_text(text: str) -> str:
    return text


def loads_preserving_numbers(data: str | bytes) -> Any:
    """Parse JSON, keeping numbers as their original text (``1.50`` stays ``"1.50"``)."""
    return json.loads(data, parse_int=_keep_text, parse_float=_keep_text)
