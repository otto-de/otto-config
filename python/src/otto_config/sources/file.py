"""Local JSON file source.

Used directly for local development and tests, and as the fallback backend for the AWS and Vault
sources when the context profile is ``local``, ``test`` or ``integration-test`` and the fallback
file is present. Mirrors Java's ``FileSource`` plus the ``isLocalProfile`` /
``isLocalFileSourceAvailable`` helpers from ``CoreSourceFactory``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from otto_config.domain import PROPERTIES_KIND, TOGGLES_KIND, Properties, Toggles
from otto_config.jsonutil import loads_preserving_numbers
from otto_config.source import RawConfig, Source

if TYPE_CHECKING:
    from otto_config.context import Context

# The conventional local fallback file, relative to the working directory. It contains a JSON
# object with "properties" and/or "toggles" sections, e.g.:
#   {"properties": {"key": "value"}, "toggles": {"flagName": {"enabled": true}}}
DEFAULT_FILE_NAME = "properties.json"


def available(path: str | Path) -> bool:
    """Whether ``path`` is an existing file."""
    return Path(path).is_file()


def should_fallback(ctx: Context, path: str | Path = DEFAULT_FILE_NAME) -> bool:
    """Whether the profile is local (see ``Context.is_local_profile``) and ``path`` exists.

    AWS and Vault source factories use this to bypass their external backend entirely.
    """
    return ctx.is_local_profile() and available(path)


class FileSource(Source):
    """Loads a :class:`RawConfig` from a JSON file, optionally from one named top-level section.

    A missing file or missing section resolves to the empty value rather than an error.
    ``parse`` receives the decoded JSON of the section (or of the whole file if ``section`` is
    empty).
    """

    def __init__(
        self,
        path: str | Path,
        section: str,
        kind: str,
        parse: Callable[[Any], RawConfig],
        empty: Callable[[], RawConfig],
    ) -> None:
        super().__init__()
        self._path = Path(path)
        self._section = section
        self._kind = kind
        self._parse = parse
        self._empty = empty

    @classmethod
    def properties(cls, path: str | Path = DEFAULT_FILE_NAME, section: str = "properties") -> FileSource:
        """A file source producing :class:`~otto_config.domain.Properties`."""
        return cls(path, section, PROPERTIES_KIND, Properties.from_obj, Properties.empty)

    @classmethod
    def toggles(cls, path: str | Path = DEFAULT_FILE_NAME, section: str = "toggles") -> FileSource:
        """A file source producing :class:`~otto_config.domain.Toggles`."""
        return cls(path, section, TOGGLES_KIND, Toggles.from_obj, Toggles.empty)

    @property
    def kind(self) -> str:
        return self._kind

    def empty(self) -> RawConfig:
        return self._empty()

    def load(self) -> RawConfig:
        try:
            data = self._path.read_bytes()
        except FileNotFoundError:
            return self.empty()

        document = loads_preserving_numbers(data)
        if self._section:
            if not isinstance(document, dict):
                raise ValueError(f"parsing {self._path}: expected a JSON object")
            if self._section not in document:
                return self.empty()
            document = document[self._section]
        return self._parse(document)
