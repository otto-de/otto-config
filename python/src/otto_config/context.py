"""The context ties together configuration, sources, providers, properties and clients."""

from __future__ import annotations

import threading

from otto_config.cache import Cache
from otto_config.client_registry import ClientRegistry
from otto_config.configuration import Configuration
from otto_config.listeners import ChangeListener, discover_change_listeners
from otto_config.registries import PropertyRegistry, ProviderRegistry
from otto_config.source import SourceRegistry, discover_sources

_LOCAL_PROFILES = frozenset({"", "local", "test", "integration-test"})


class Context:
    """Everything needed to load, aggregate and refresh configuration for one application.

    Holds the bootstrap configuration (used to read ``otto.config.*`` keys) and the source,
    provider, property and client registries. Mirrors Java's ``Context``.

    Sources enabled via ``otto.config.sources.enabled`` in the bootstrap configuration are
    discovered and registered during construction.
    """

    def __init__(
        self,
        app_name: str,
        *,
        profile: str = "",
        exclude_secrets: bool = False,
        configuration: Configuration[str] | None = None,
        client_registry: ClientRegistry | None = None,
        property_registry: PropertyRegistry | None = None,
    ) -> None:
        self._app_name = app_name
        self._profile = profile
        self._exclude_secrets = exclude_secrets
        self._configuration_lock = threading.RLock()
        self._configuration: Configuration[str] = configuration if configuration is not None else Cache[str]()

        self._client_registry = client_registry if client_registry is not None else ClientRegistry()
        self._provider_registry = ProviderRegistry()
        self._property_registry = property_registry if property_registry is not None else PropertyRegistry()

        # Registered up front so source factories can reach the registry through the context
        # while discovery is still running.
        self._source_registry = SourceRegistry()
        for source in discover_sources(self):
            self._source_registry.register(source)

        self._change_listeners: list[ChangeListener] = discover_change_listeners(self)

    @classmethod
    def from_app_name(cls, app_name: str) -> Context:
        """Create a context with the ``default`` profile and an empty bootstrap configuration."""
        return cls(app_name, profile="default")

    @classmethod
    def from_configuration(cls, app_name: str, profile: str, configuration: Configuration[str]) -> Context:
        return cls(app_name, profile=profile, configuration=configuration)

    @property
    def app_name(self) -> str:
        return self._app_name

    @property
    def profile(self) -> str:
        return self._profile

    @property
    def exclude_secrets(self) -> bool:
        """Whether secret-bearing sources are excluded from aggregated providers and endpoints."""
        return self._exclude_secrets

    @property
    def configuration(self) -> Configuration[str]:
        with self._configuration_lock:
            return self._configuration

    @configuration.setter
    def configuration(self, configuration: Configuration[str]) -> None:
        with self._configuration_lock:
            self._configuration = configuration

    @property
    def client_registry(self) -> ClientRegistry:
        return self._client_registry

    @property
    def source_registry(self) -> SourceRegistry:
        return self._source_registry

    @property
    def provider_registry(self) -> ProviderRegistry:
        return self._provider_registry

    @property
    def property_registry(self) -> PropertyRegistry:
        return self._property_registry

    def is_local_profile(self) -> bool:
        """Whether the profile is ``local``, ``test`` or ``integration-test`` (or unset).

        For these profiles sources fall back to a local file instead of their external backend.
        """
        return self._profile.lower() in _LOCAL_PROFILES

    def refresh(self) -> None:
        """Full refresh: reload all registered providers and properties from scratch."""
        self._provider_registry.refresh()
        self._property_registry.refresh()

    def poll_and_refresh(self) -> None:
        """Poll the change listeners and, if there are any, refresh providers and properties in place.

        A no-op if no change listeners were discovered.
        """
        if not self._change_listeners:
            return
        for listener in self._change_listeners:
            listener.poll_and_refresh()
        self._provider_registry.refresh_in_place()
        self._property_registry.refresh_in_place()
