"""Mounts the otto-config REST configuration endpoint on a FastAPI application.

Requires FastAPI (``pip install otto-config[fastapi]``)::

    app = FastAPI()
    if endpoint.enabled(ctx):
        app.include_router(create_router(ctx))
"""

from __future__ import annotations

try:
    from fastapi import APIRouter
    from fastapi.responses import JSONResponse, PlainTextResponse, Response
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "The FastAPI integration requires FastAPI; install it with: pip install otto-config[fastapi]"
    ) from e

from otto_config.context import Context
from otto_config.endpoint import EndpointHandler, enabled

__all__ = ["create_router", "enabled"]


def create_router(ctx: Context, handler: EndpointHandler | None = None) -> APIRouter:
    """Build a router serving the four configuration routes, backed by an :class:`EndpointHandler`.

    Pass an existing ``handler`` to reuse it; otherwise one is created for ``ctx``. It is
    available afterwards as ``router.otto_config_handler``.
    """
    handler = handler or EndpointHandler(ctx)
    router = APIRouter()

    def values(app: str | None) -> Response:
        result = handler.get_values(app)
        if result is None:
            return PlainTextResponse("Not Found", status_code=404)
        return JSONResponse(result)

    def value(app: str | None, key: str) -> Response:
        result = handler.get_value(key, app)
        if result is None:
            return PlainTextResponse("Not Found", status_code=404)
        return PlainTextResponse(result)

    # Registration order matters: the literal /configs routes must win over /{app}/configs.
    @router.get("/configs")
    def own_values() -> Response:
        return values(None)

    @router.get("/configs/{key}")
    def own_value(key: str) -> Response:
        return value(None, key)

    @router.get("/{app}/configs")
    def app_values(app: str) -> Response:
        return values(app)

    @router.get("/{app}/configs/{key}")
    def app_value(app: str, key: str) -> Response:
        return value(app, key)

    router.otto_config_handler = handler  # type: ignore[attr-defined]
    return router
