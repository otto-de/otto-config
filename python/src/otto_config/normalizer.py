"""Property name variants for relaxed binding.

Mirrors Java's ``PropertyNameNormalizer.generateVariants``.
"""

from __future__ import annotations


def generate_variants(name: str) -> list[str]:
    """Generate camelCase, kebab-case and snake_case variants of a dotted property name.

    Returns an empty list if ``name`` is all-lowercase without hyphens or underscores, since no
    variant could help in that case.
    """
    if "-" not in name and "_" not in name and name == name.lower():
        return []

    camel: list[str] = []
    kebab: list[str] = []
    underscore: list[str] = []
    lower_underscore: list[str] = []
    upper_underscore: list[str] = []

    for segment in name.split("."):
        camel.append(_to_camel_case(segment))
        kebab.append(_to_kebab_case(segment))
        with_underscore = segment.replace("-", "_")
        underscore.append(with_underscore)
        lower_underscore.append(with_underscore.lower())
        upper_underscore.append(with_underscore.upper())

    return [
        ".".join(camel),
        ".".join(kebab),
        ".".join(underscore),
        ".".join(lower_underscore),
        ".".join(upper_underscore),
        name.replace("-", "_"),
        name.replace("_", "-"),
    ]


def _to_camel_case(segment: str) -> str:
    if "-" not in segment and "_" not in segment:
        return segment

    result: list[str] = []
    capitalize_next = False
    for char in segment:
        if char in "-_":
            capitalize_next = True
        elif capitalize_next:
            result.append(char.upper())
            capitalize_next = False
        else:
            result.append(char.lower())
    return "".join(result)


def _to_kebab_case(segment: str) -> str:
    if not segment:
        return segment

    with_hyphens = segment.replace("_", "-")

    if all(c.isupper() for c in with_hyphens if c.isalpha()):
        return with_hyphens.lower()

    result: list[str] = []
    for i, char in enumerate(with_hyphens):
        if char.isupper():
            if i > 0 and with_hyphens[i - 1] != "-":
                result.append("-")
            result.append(char.lower())
        else:
            result.append(char)
    return "".join(result)
