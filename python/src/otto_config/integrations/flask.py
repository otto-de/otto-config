"""Mounts the otto-config REST configuration endpoint on a Flask application.

Requires Flask (``pip install otto-config[flask]``)::

    app = Flask(__name__)
    if endpoint.enabled(ctx):
        app.register_blueprint(create_blueprint(ctx))
"""

from __future__ import annotations

try:
    from flask import Blueprint, Response
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "The Flask integration requires Flask; install it with: pip install otto-config[flask]"
    ) from e

from otto_config.context import Context
from otto_config.endpoint import EndpointHandler, enabled
from otto_config.endpoint import Response as EndpointResponse

__all__ = ["create_blueprint", "enabled"]


def _to_flask(response: EndpointResponse) -> Response:
    return Response(response.body, status=response.status, content_type=response.content_type)


def create_blueprint(
    ctx: Context, handler: EndpointHandler | None = None, name: str = "otto_config"
) -> Blueprint:
    """Build a blueprint serving the four configuration routes, backed by an :class:`EndpointHandler`.

    Pass an existing ``handler`` to reuse it; otherwise one is created for ``ctx``. Routing is
    delegated to :meth:`EndpointHandler.handle`, so it behaves identically across frameworks.
    """
    handler = handler or EndpointHandler(ctx)
    blueprint = Blueprint(name, __name__)

    @blueprint.get("/configs", defaults={"app": None, "key": None})
    @blueprint.get("/configs/<key>", defaults={"app": None})
    @blueprint.get("/<app>/configs", defaults={"key": None})
    @blueprint.get("/<app>/configs/<key>")
    def serve(app: str | None, key: str | None) -> Response:
        segments = [segment for segment in (app, "configs", key) if segment is not None]
        return _to_flask(handler.handle("/".join(segments)))

    blueprint.otto_config_handler = handler  # type: ignore[attr-defined]
    return blueprint
