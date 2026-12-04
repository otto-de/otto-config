"""Registry of shared service clients (boto3 clients, Vault clients, ...)."""

from __future__ import annotations

from typing import Any

from otto_config.registry import MapRegistry


class ClientRegistry(MapRegistry[str, Any]):
    """Stores singleton client instances so that multiple sources can share one.

    Mirrors Java's ``ClientRegistry``. Clients are keyed by a well-known name (each source module
    exposes its key as a ``CLIENT_KEY`` constant, e.g. ``otto_config.sources.ssm.CLIENT_KEY``), so
    a pre-configured client, e.g. a stub in tests or one with a custom endpoint, can be registered
    before the :class:`~otto_config.context.Context` is created and is then used by the sources.
    ``register_if_absent`` doubles as get-or-create: if the factory raises, nothing is registered.
    """
