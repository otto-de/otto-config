"""A full FastAPI demonstration of otto-config.

All six source kinds enabled, the REST configuration endpoint mounted, dataclass binding and
background refresh scheduling. Mirrors the Go ``gin-framework`` demo. Port comes from the
``SERVER_PORT`` environment variable (default 8080).

Start the local stack and run (from the repository root)::

    ./demo/ci/start_vault.sh && source .env     # or: docker compose -f demo/local/docker-compose.yml up -d
    cd demo/python && uv sync
    uv run python fastapi_framework.py

Or run fully offline against ``properties.json``::

    OTTO_CONFIG_PROFILE=local uv run python fastapi_framework.py

Then try ``curl localhost:8080/configs``, ``/configs/myKey1``, ``/otto-config/configs``,
``/config`` (the fixture payload checked by the e2e tests) and ``/demo-config``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Any

import uvicorn
from fastapi import FastAPI
from otto_config import ConfigurationProvider, scheduler
from otto_config.bind import register
from otto_config.integrations.fastapi import create_router, enabled

from demo_common import DemoConfig, config_payload, configure_logging, create_context, env_or

logger = logging.getLogger("demo.fastapi")


def create_app() -> FastAPI:
    ctx = create_context(notifications=True, endpoint=True)

    config = DemoConfig()
    register(ctx, "demo-config", config)
    provider = ConfigurationProvider(ctx)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        refresher = scheduler.start_default(ctx)
        try:
            yield
        finally:
            if refresher:
                refresher.stop()

    app = FastAPI(title="otto-config FastAPI demo", lifespan=lifespan)

    if enabled(ctx):
        app.include_router(create_router(ctx))

    @app.get("/config")
    def config_values() -> dict[str, object]:
        return config_payload(provider)

    @app.get("/demo-config")
    def demo_config() -> dict[str, Any]:
        return asdict(config)

    return app


if __name__ == "__main__":
    configure_logging()
    port = int(env_or("SERVER_PORT", "8080"))
    logger.info("Python/FastAPI demo listening on http://0.0.0.0:%d", port)
    uvicorn.run(create_app(), host="0.0.0.0", port=port)
