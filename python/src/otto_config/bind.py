"""Dataclass binding of configuration values.

The Python counterpart of Go's struct-tag binding and Java's ``@PropertyValue``. Declare fields
with :func:`config_field`::

    @dataclass
    class AppConfig:
        database_url: str = config_field("database.url", default="jdbc:h2:mem:testdb")
        search_enabled: bool = config_field("feature.search.enabled", default=False)
        hosts: list[str] = config_field("hosts", default_factory=list)

    cfg = AppConfig()
    bind(provider, cfg)                       # one-shot binding
    register(ctx, "app-config", cfg)          # re-bound on every refresh

Supported field types are ``str``, ``bool``, ``int``, ``float`` and ``list[str]`` (comma-separated),
optionally ``| None``. Fields that are dataclass instances are bound recursively.
"""

from __future__ import annotations

import dataclasses
import logging
import threading
import types
import typing
import weakref
from typing import Any

from otto_config.configuration import Configuration, split_list
from otto_config.context import Context
from otto_config.convert import convert_value
from otto_config.provider import ConfigurationProvider
from otto_config.refreshable import Refreshable

logger = logging.getLogger(__name__)

_KEY = "otto_config.key"
_DEFAULT = "otto_config.default"
_DEFAULT_FACTORY = "otto_config.default_factory"


class BindError(Exception):
    """Raised when a target cannot be bound (invalid target or unsupported field type)."""


def config_field(
    key: str,
    *,
    default: Any = dataclasses.MISSING,
    default_factory: Any = dataclasses.MISSING,
) -> Any:
    """Declare a dataclass field bound to configuration ``key``.

    A key with no configuration value, or whose value cannot be converted to the field's type,
    takes ``default`` (or the result of ``default_factory``). Without either, the field keeps its
    current value.
    """
    metadata: dict[str, Any] = {_KEY: key}
    if default is not dataclasses.MISSING:
        metadata[_DEFAULT] = default
    if default_factory is not dataclasses.MISSING:
        metadata[_DEFAULT_FACTORY] = default_factory
    return dataclasses.field(default=default, default_factory=default_factory, metadata=metadata)


def bind(config: Configuration[str], target: object) -> None:
    """Populate the :func:`config_field` fields of the dataclass instance ``target`` from ``config``.

    Raises :class:`BindError` if ``target`` is not a dataclass instance or a field has an
    unsupported type. Values that do not convert to the field's type are treated as not found.
    """
    if not dataclasses.is_dataclass(target) or isinstance(target, type):
        raise BindError(f"bind: target must be a dataclass instance, got {type(target).__name__}")
    _bind_dataclass(config, target)


def _bind_dataclass(config: Configuration[str], target: Any) -> None:
    hints = typing.get_type_hints(type(target))
    for field in dataclasses.fields(target):
        key = field.metadata.get(_KEY)
        value = getattr(target, field.name)

        if key is None:
            if dataclasses.is_dataclass(value) and not isinstance(value, type):
                _bind_dataclass(config, value)
            continue

        field_type = _supported_type(field, hints[field.name])
        raw = config.get_value(key)
        converted = None if raw is None else _convert(raw, field_type)
        if converted is not None:
            setattr(target, field.name, converted)
        elif _DEFAULT in field.metadata:
            setattr(target, field.name, field.metadata[_DEFAULT])
        elif _DEFAULT_FACTORY in field.metadata:
            setattr(target, field.name, field.metadata[_DEFAULT_FACTORY]())


def _supported_type(field: dataclasses.Field[Any], hint: Any) -> Any:
    """The field's type with ``| None`` unwrapped; raises :class:`BindError` if unsupported."""
    field_type = _unwrap_optional(hint)
    if field_type in (str, bool, int, float):
        return field_type
    if typing.get_origin(field_type) is list and typing.get_args(field_type) == (str,):
        return field_type
    raise BindError(f"bind: field {field.name} (key {field.metadata[_KEY]!r}): unsupported type {hint}")


def _convert(raw: str, field_type: Any) -> Any:
    """Convert ``raw`` to ``field_type``; ``None`` if it cannot be converted."""
    if typing.get_origin(field_type) is list:
        return split_list(raw)
    return convert_value(raw, field_type)


def _unwrap_optional(hint: Any) -> Any:
    if typing.get_origin(hint) in (typing.Union, types.UnionType):
        args = [arg for arg in typing.get_args(hint) if arg is not type(None)]
        if len(args) == 1:
            return args[0]
    return hint


class Binder(Refreshable):
    """Re-applies :func:`bind` to its target on every refresh."""

    def __init__(self, config: Configuration[str], target: object) -> None:
        self._config = config
        self._target = target

    def refresh(self) -> None:
        # Errors are logged rather than propagated, like other refreshables in this library, so
        # one bad target cannot break Context.refresh() for everything else.
        try:
            bind(self._config, self._target)
        except BindError:
            logger.exception("failed to re-bind configuration")


# One aggregated provider per context, shared by every register() call for that context, so
# bound targets do not each re-aggregate the sources and one refresh keeps them all consistent.
_providers_lock = threading.Lock()
_providers: weakref.WeakKeyDictionary[Context, ConfigurationProvider] = weakref.WeakKeyDictionary()


def _shared_provider(ctx: Context) -> ConfigurationProvider:
    with _providers_lock:
        provider = _providers.get(ctx)
        if provider is None:
            provider = ConfigurationProvider(ctx)
            _providers[ctx] = provider
        return provider


def register(ctx: Context, name: str, target: object) -> Binder:
    """Bind ``target`` from the context's aggregated configuration and keep it up to date.

    Performs an initial :func:`bind` from the same ``properties`` + ``toggles`` data as
    :class:`~otto_config.provider.ConfigurationProvider`, then registers a :class:`Binder` under
    ``name`` in the context's property registry, so ``target`` is re-bound on every
    ``Context.refresh()`` / ``poll_and_refresh()``. Mirrors Java's ``@PropertyValue(refreshable=true)``.

    ``name`` must be unique per bound target; registering the same name again returns the
    existing binder without binding the new target, and fails if the name is held by something
    that is not a :class:`Binder`.
    """
    registry = ctx.property_registry
    existing = registry.get(name)
    if existing is not None:
        return _as_binder(name, existing)

    provider = _shared_provider(ctx)
    bind(provider, target)
    return _as_binder(name, registry.register_if_absent(name, lambda: Binder(provider, target)))


def _as_binder(name: str, value: object) -> Binder:
    if not isinstance(value, Binder):
        raise BindError(f"bind: property registry entry {name!r} is a {type(value).__name__}, not a Binder")
    return value
