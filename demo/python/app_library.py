"""Using otto-config as a plain library inside a long-running application.

No HTTP server and no REST endpoint: configuration values are read directly in Python via the
provider (and via a bound dataclass) and refreshed in the background by the scheduler. This is the
pattern to follow when otto-config just needs to feed values into your own application logic.

Start the local stack and run (from the repository root)::

    ./demo/ci/start_vault.sh && source .env     # or: docker compose -f demo/local/docker-compose.yml up -d
    cd demo/python && uv sync
    uv run python app_library.py

Or run fully offline against ``properties.json``::

    OTTO_CONFIG_PROFILE=local uv run python app_library.py
"""

from __future__ import annotations

import logging
import signal
import threading

from otto_config import ConfigurationProvider, scheduler
from otto_config.bind import register

from demo_common import DemoConfig, configure_logging, create_context

logger = logging.getLogger("demo.app_library")


def main() -> None:
    configure_logging()
    logger.info("Starting direct otto-config usage example...")

    ctx = create_context(notifications=False, endpoint=False)

    # The provider is the whole public API for reading aggregated values; no server needed.
    provider = ConfigurationProvider(ctx)

    # register() populates the dataclass once and keeps it up to date on every refresh.
    config = DemoConfig()
    register(ctx, "demo-config", config)

    # Keep values fresh in the background (periodic full refresh + fast event-driven poll),
    # like the Spring/Helidon integrations do automatically.
    refresher = scheduler.start_default(ctx)

    def print_values() -> None:
        print("--- current configuration ---")
        print("myKey1 (via provider) =", provider.get_value_or("myKey1", "<missing>"))
        print("myKey1 (via bound dataclass) =", config.my_key1)
        print("myKey2 =", config.my_key2)
        print("logging.enabled =", config.logging_enabled)
        print("some_secret =", provider.get_value_or("some_secret", "<missing>"))
        print("some_ssm_value =", provider.get_value_or("some_ssm_value", "<missing>"))

    print_values()

    # Simulate a long-running application that periodically reads the (possibly refreshed)
    # configuration, until interrupted.
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    while not stop.wait(30):
        print_values()

    logger.info("Shutting down direct otto-config usage example...")
    if refresher:
        refresher.stop()


if __name__ == "__main__":
    main()
