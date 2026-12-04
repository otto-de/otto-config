"""Components that can reload their state."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Refreshable(ABC):
    """Implemented by components that can reload their state."""

    @abstractmethod
    def refresh(self) -> None:
        """Reload from scratch."""

    def refresh_in_place(self) -> None:
        """Lighter-weight refresh used by event-driven notifications.

        Defaults to :meth:`refresh`, mirroring Java's ``Refreshable.refreshInPlace()``.
        """
        self.refresh()
