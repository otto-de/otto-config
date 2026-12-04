"""Background refresh loops for a context.

Plain Python applications have no framework-managed scheduler, so this provides the equivalent of
Java's Spring/Helidon ``RefreshScheduler``: a full ``Context.refresh()`` every 5 minutes plus,
independently, a ``Context.poll_and_refresh()`` every 10 seconds for event-driven sources.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from types import TracebackType

from otto_config.configuration import get_value_as_bool
from otto_config.context import Context

logger = logging.getLogger(__name__)

ENABLED_CONFIG_KEY = "otto.config.refresh.enabled"

DEFAULT_REFRESH_INTERVAL = 5 * 60.0
DEFAULT_POLL_INTERVAL = 10.0


def enabled(ctx: Context) -> bool:
    """Whether scheduled refresh should run, per ``otto.config.refresh.enabled`` (default true)."""
    return get_value_as_bool(ctx.configuration, ENABLED_CONFIG_KEY, True)


class Scheduler:
    """Runs two independent daemon threads against a context.

    One performs a full :meth:`~otto_config.context.Context.refresh` every ``refresh_interval``
    seconds, the other a :meth:`~otto_config.context.Context.poll_and_refresh` every
    ``poll_interval`` seconds (a no-op if no change listeners were discovered). Non-positive
    intervals fall back to the defaults. A failing tick is logged and does not stop the loop.
    Usable as a context manager.
    """

    def __init__(
        self,
        ctx: Context,
        refresh_interval: float = DEFAULT_REFRESH_INTERVAL,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
    ) -> None:
        self._ctx = ctx
        self._refresh_interval = refresh_interval if refresh_interval > 0 else DEFAULT_REFRESH_INTERVAL
        self._poll_interval = poll_interval if poll_interval > 0 else DEFAULT_POLL_INTERVAL
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        """Launch the background loops. Call at most once."""
        if self._threads:
            raise RuntimeError("scheduler already started")
        self._threads = [
            self._spawn("otto-config-refresh", self._refresh_interval, self._ctx.refresh),
            self._spawn("otto-config-poll", self._poll_interval, self._ctx.poll_and_refresh),
        ]

    def _spawn(self, name: str, interval: float, tick: Callable[[], None]) -> threading.Thread:
        thread = threading.Thread(target=self._loop, args=(name, interval, tick), name=name, daemon=True)
        thread.start()
        return thread

    def _loop(self, name: str, interval: float, tick: Callable[[], None]) -> None:
        while not self._stop.wait(interval):
            try:
                tick()
            except Exception:
                logger.exception("%s tick failed", name)

    def stop(self, timeout: float | None = None) -> None:
        """Signal both loops to exit and wait for them (up to ``timeout`` seconds each).

        Safe to call more than once. A poll in flight (SQS long polling takes up to 20 seconds)
        finishes before its loop exits.
        """
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout)

    def __enter__(self) -> Scheduler:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()


def start_default(ctx: Context) -> Scheduler | None:
    """Start a scheduler with default intervals if :func:`enabled`, else return ``None``.

    The simplest way for a plain Python application to opt into background refresh.
    """
    if not enabled(ctx):
        return None
    scheduler = Scheduler(ctx)
    scheduler.start()
    return scheduler
