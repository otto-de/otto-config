"""A full Flask demonstration of otto-config.

The same as ``fastapi_framework.py``, for Flask: all six source kinds enabled, the REST
configuration endpoint mounted, dataclass binding and background refresh scheduling. Port comes from
the ``SERVER_PORT`` environment variable (default 8080).

Start the local stack and run (from the repository root)::

    ./demo/ci/start_vault.sh && source .env     # or: docker compose -f demo/local/docker-compose.yml up -d
    cd demo/python && uv sync
    uv run python flask_framework.py

Or run fully offline against ``properties.json``::

    OTTO_CONFIG_PROFILE=local uv run python flask_framework.py
"""

from __future__ import annotations

import logging
from dataclasses import asdict

from flask import Flask, jsonify
from flask.typing import ResponseReturnValue
from otto_config import ConfigurationProvider, scheduler
from otto_config.bind import register
from otto_config.integrations.flask import create_blueprint, enabled

from demo_common import DemoConfig, config_payload, configure_logging, create_context, env_or

logger = logging.getLogger("demo.flask")


def create_app() -> Flask:
    ctx = create_context(notifications=True, endpoint=True)

    config = DemoConfig()
    register(ctx, "demo-config", config)
    provider = ConfigurationProvider(ctx)

    # Daemon threads: they end with the process, so no explicit shutdown hook is needed.
    scheduler.start_default(ctx)

    app = Flask(__name__)

    if enabled(ctx):
        app.register_blueprint(create_blueprint(ctx))

    @app.get("/config")
    def config_values() -> ResponseReturnValue:
        return jsonify(config_payload(provider))

    @app.get("/demo-config")
    def demo_config() -> ResponseReturnValue:
        return jsonify(asdict(config))

    return app


if __name__ == "__main__":
    configure_logging()
    port = int(env_or("SERVER_PORT", "8080"))
    logger.info("Python/Flask demo listening on http://0.0.0.0:%d", port)
    create_app().run(host="0.0.0.0", port=port)
