"""Change listeners poll an external notification channel and refresh matching sources."""

from __future__ import annotations

import importlib
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from otto_config.context import Context


class ChangeListener(Protocol):
    """Polls an external notification channel (e.g. SQS) and refreshes matching sources.

    Mirrors Java's ``SourceChangeEventListener``.
    """

    def poll_and_refresh(self) -> None: ...


ChangeListenerFactory = Callable[["Context"], ChangeListener | None]

_factories_lock = threading.RLock()
_factories: list[ChangeListenerFactory] = []

_BUILTIN_LISTENER_MODULES = ("otto_config.events",)


def register_change_listener_factory(factory: ChangeListenerFactory) -> None:
    """Register a factory evaluated while a context is constructed.

    The factory returns a :class:`ChangeListener`, or ``None`` if its preconditions (e.g. required
    configuration keys) are not met.
    """
    with _factories_lock:
        _factories.append(factory)


def discover_change_listeners(ctx: Context) -> list[ChangeListener]:
    for module in _BUILTIN_LISTENER_MODULES:
        importlib.import_module(module)
    with _factories_lock:
        factories = list(_factories)
    listeners: list[ChangeListener] = []
    for factory in factories:
        listener = factory(ctx)
        if listener is not None:
            listeners.append(listener)
    return listeners
