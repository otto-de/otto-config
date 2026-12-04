"""Otto Config: dynamic, centralized configuration management.

A Python port of the ``de.otto.config`` Java library. Aggregates values from multiple sources (AWS
AppConfig, Secrets Manager, Parameter Store, S3 feature toggles, Hashicorp Vault and local files)
into a single, relaxed-binding configuration view, with optional auto-refresh via polling or
event-driven (SQS/EventBridge) notifications.

Quick start::

    from otto_config import Cache, ConfigurationProvider, Context, get_value_as_bool

    bootstrap = Cache({"otto.config.sources.enabled": "aws.appconfig.properties,aws.ssm"})
    ctx = Context("my-application", profile="production", configuration=bootstrap)
    provider = ConfigurationProvider(ctx)

    database_url = provider.get_value_or("database.url", "jdbc:h2:mem:testdb")
    search_enabled = get_value_as_bool(provider, "feature.search.enabled", False)
"""

from otto_config.cache import Cache
from otto_config.client_registry import ClientRegistry
from otto_config.combined import CombinedPropertiesSource
from otto_config.configuration import (
    Configuration,
    ConfigurationOverride,
    get_value_as_bool,
    get_value_as_int,
    get_value_as_string,
    get_value_as_string_or,
    get_values,
    split_list,
    with_overrides,
)
from otto_config.context import Context
from otto_config.convert import get_value_by_type
from otto_config.listeners import ChangeListener, register_change_listener_factory
from otto_config.normalizer import generate_variants
from otto_config.property import (
    Property,
    PropertyVersion,
    RefreshableProperty,
    RefreshablePropertyVersion,
    register_refreshable_property,
    register_refreshable_property_version,
)
from otto_config.provider import ConfigurationProvider, Provider
from otto_config.refreshable import Refreshable
from otto_config.registries import PropertyRegistry, ProviderRegistry
from otto_config.registry import ListRegistry, MapRegistry
from otto_config.source import (
    ChangeEvent,
    RawConfig,
    Source,
    SourceRegistry,
    aggregate,
    discover_sources,
    register_source_factory,
    source_factory,
)

__all__ = [
    "Cache",
    "ChangeEvent",
    "ChangeListener",
    "ClientRegistry",
    "CombinedPropertiesSource",
    "Configuration",
    "ConfigurationOverride",
    "ConfigurationProvider",
    "Context",
    "ListRegistry",
    "MapRegistry",
    "Property",
    "PropertyRegistry",
    "PropertyVersion",
    "Provider",
    "ProviderRegistry",
    "RawConfig",
    "Refreshable",
    "RefreshableProperty",
    "RefreshablePropertyVersion",
    "Source",
    "SourceRegistry",
    "aggregate",
    "discover_sources",
    "generate_variants",
    "get_value_as_bool",
    "get_value_as_int",
    "get_value_as_string",
    "get_value_as_string_or",
    "get_value_by_type",
    "get_values",
    "register_change_listener_factory",
    "register_refreshable_property",
    "register_refreshable_property_version",
    "register_source_factory",
    "source_factory",
    "split_list",
    "with_overrides",
]
