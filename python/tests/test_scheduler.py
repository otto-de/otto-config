import threading
import time

from conftest import bootstrap
from otto_config import Context
from otto_config.scheduler import (
    DEFAULT_POLL_INTERVAL,
    DEFAULT_REFRESH_INTERVAL,
    Scheduler,
    enabled,
    start_default,
)


class CountingContext(Context):
    def __init__(self, **kwargs):
        super().__init__("app", **kwargs)
        self.refreshes = 0
        self.polls = 0
        self.polled = threading.Event()

    def refresh(self) -> None:
        self.refreshes += 1

    def poll_and_refresh(self) -> None:
        self.polls += 1
        self.polled.set()
        if self.polls == 1:
            raise RuntimeError("a failing tick must not stop the loop")


def test_runs_both_loops_and_survives_failing_ticks():
    ctx = CountingContext()
    scheduler = Scheduler(ctx, refresh_interval=0.01, poll_interval=0.01)
    scheduler.start()
    deadline = time.monotonic() + 5
    while (ctx.polls < 3 or ctx.refreshes < 1) and time.monotonic() < deadline:
        time.sleep(0.01)
    scheduler.stop(timeout=5)

    assert ctx.polls >= 3
    assert ctx.refreshes >= 1

    polls_after_stop = ctx.polls
    time.sleep(0.05)
    assert ctx.polls == polls_after_stop


def test_stop_is_idempotent_and_safe_before_start():
    scheduler = Scheduler(CountingContext())
    scheduler.stop()
    scheduler.stop()


def test_non_positive_intervals_fall_back_to_defaults():
    scheduler = Scheduler(CountingContext(), refresh_interval=0, poll_interval=-1)
    assert scheduler._refresh_interval == DEFAULT_REFRESH_INTERVAL
    assert scheduler._poll_interval == DEFAULT_POLL_INTERVAL


def test_context_manager_starts_and_stops():
    ctx = CountingContext()
    with Scheduler(ctx, refresh_interval=0.01, poll_interval=0.01) as scheduler:
        assert ctx.polled.wait(5)
    assert all(not thread.is_alive() for thread in scheduler._threads)


def test_start_default_respects_the_enabled_flag():
    disabled = CountingContext(configuration=bootstrap(otto__config__refresh__enabled="false"))
    assert not enabled(disabled)
    assert start_default(disabled) is None

    scheduler = start_default(CountingContext())
    assert scheduler is not None
    scheduler.stop()
