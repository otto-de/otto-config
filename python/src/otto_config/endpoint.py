"""Framework-independent implementation of the REST configuration endpoint.

Serves::

    GET /configs                 all values for the context's own app, as JSON
    GET /configs/{key}           a single value for the context's own app, as plain text
    GET /{app}/configs           all values for {app}, as JSON
    GET /{app}/configs/{key}     a single value for {app}, as plain text

Every exposed provider is built with secrets excluded, regardless of the context's own
``exclude_secrets`` setting, so the endpoint never leaks secret-bearing properties. Mirrors Java's
``ProviderEndpoint``; see :mod:`otto_config.integrations.fastapi` and
:mod:`otto_config.integrations.flask` for web framework bindings.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass

from otto_config.configuration import get_value_as_bool, get_values
from otto_config.context import Context
from otto_config.provider import ConfigurationProvider

# Gates whether the endpoint should be mounted at all (checked by callers, not by the handler
# itself, mirroring Java's "otto.config.endpoint.configs.enabled").
ENABLED_CONFIG_KEY = "otto.config.endpoint.configs.enabled"

# Additional app names (besides the context's own) that the endpoint should expose.
APPS_CONFIG_KEY = "otto.config.endpoint.configs.apps"


def enabled(ctx: Context) -> bool:
    """Whether the endpoint should be mounted, per ``otto.config.endpoint.configs.enabled``."""
    return get_value_as_bool(ctx.configuration, ENABLED_CONFIG_KEY, False)


@dataclass(frozen=True)
class Response:
    """A framework-neutral HTTP response."""

    status: int
    body: str = ""
    content_type: str = "text/plain; charset=utf-8"


_NOT_FOUND = Response(404, "Not Found")


class EndpointHandler:
    """Serves the configuration endpoint for the context's app plus any additional configured apps.

    Providers are built eagerly (mirroring Java's ``ProviderEndpoint.registerProviders``) and also
    registered with the context's provider registry, so ``ctx.refresh()`` / ``poll_and_refresh()``
    refresh them too.
    """

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx
        self._lock = threading.RLock()
        self._providers: dict[str, ConfigurationProvider] = {}
        for app in self._app_names():
            self._create_provider(app)

    def _app_names(self) -> list[str]:
        """The deduplicated apps to expose: the context's own plus those in ``APPS_CONFIG_KEY``."""
        names = [self._ctx.app_name]
        names.extend(app for app in get_values(self._ctx.configuration, APPS_CONFIG_KEY) if app not in names)
        return names

    def _create_provider(self, app: str) -> None:
        # A fresh context for the app: same profile and bootstrap configuration, secrets excluded.
        app_ctx = Context(
            app,
            profile=self._ctx.profile,
            configuration=self._ctx.configuration,
            exclude_secrets=True,
        )
        provider = ConfigurationProvider(app_ctx)
        with self._lock:
            self._providers[app] = provider
        self._ctx.provider_registry.register(provider)

    def get_values(self, app: str | None = None) -> dict[str, str] | None:
        """All values for ``app`` (default: the context's own app), or ``None`` for an unknown app."""
        provider = self._provider(app)
        return None if provider is None else provider.properties()

    def get_value(self, key: str, app: str | None = None) -> str | None:
        """The value for ``key``; ``None`` only for an unknown app, ``""`` for an unknown key.

        Like Java's ``ConfigurationEndpoint``: an unknown app is a 404, but an unknown key is a
        200 with an empty body.
        """
        provider = self._provider(app)
        return None if provider is None else provider.get_value_or(key, "")

    def _provider(self, app: str | None) -> ConfigurationProvider | None:
        with self._lock:
            return self._providers.get(self._ctx.app_name if app is None else app)

    def handle(self, path: str) -> Response:
        """Route a GET request path to the matching endpoint.

        A literal leading ``configs`` segment always wins over the ``{app}`` route, as in Java's
        Spring MVC / JAX-RS routers.
        """
        segments = path.strip("/").split("/")
        if segments[0] == "configs" and len(segments) <= 2:
            return (
                self._values_response(None) if len(segments) == 1 else self._value_response(None, segments[1])
            )
        if len(segments) == 2 and segments[1] == "configs":
            return self._values_response(segments[0])
        if len(segments) == 3 and segments[1] == "configs":
            return self._value_response(segments[0], segments[2])
        return _NOT_FOUND

    def _values_response(self, app: str | None) -> Response:
        values = self.get_values(app)
        if values is None:
            return _NOT_FOUND
        return Response(200, json.dumps(values), "application/json")

    def _value_response(self, app: str | None, key: str) -> Response:
        value = self.get_value(key, app)
        return _NOT_FOUND if value is None else Response(200, value)
