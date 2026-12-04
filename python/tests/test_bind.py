from dataclasses import dataclass, field

import pytest

from conftest import StubSource
from otto_config import Cache, Context
from otto_config import bind as bind_module
from otto_config.bind import Binder, BindError, bind, config_field, register


@dataclass
class Server:
    host: str = config_field("server.host")
    port: int = config_field("server.port", default=8080)


@dataclass
class AppConfig:
    database_url: str = config_field("database.url", default="jdbc:h2:mem:testdb")
    search_enabled: bool = config_field("feature.search.enabled", default=False)
    ratio: float = config_field("ratio", default=0.5)
    hosts: list[str] = config_field("hosts", default_factory=list)
    timeout: int | None = config_field("timeout", default=None)
    untagged: str = "keep"
    server: Server = field(default_factory=lambda: Server(host="localhost"))


def test_binds_values_of_every_supported_type():
    cfg = AppConfig()
    bind(
        Cache(
            {
                "database.url": "postgres://db",
                "feature.search.enabled": "true",
                "ratio": "2.5",
                "hosts": "a, b ,c",
                "timeout": "30",
                "server.port": "9000",
                "server.host": "example.org",
            }
        ),
        cfg,
    )

    assert cfg.database_url == "postgres://db"
    assert cfg.search_enabled is True
    assert cfg.ratio == 2.5
    assert cfg.hosts == ["a", "b", "c"]
    assert cfg.timeout == 30
    assert cfg.untagged == "keep"
    assert cfg.server.port == 9000
    assert cfg.server.host == "example.org"


def test_defaults_apply_when_keys_are_missing():
    cfg = AppConfig()
    bind(Cache[str](), cfg)
    assert (cfg.database_url, cfg.search_enabled, cfg.ratio, cfg.hosts, cfg.timeout) == (
        "jdbc:h2:mem:testdb",
        False,
        0.5,
        [],
        None,
    )
    assert cfg.server.port == 8080


def test_field_without_default_keeps_its_value_when_the_key_is_missing():
    cfg = AppConfig()
    bind(Cache[str](), cfg)
    assert cfg.server.host == "localhost"


def test_default_applies_when_value_cannot_be_converted():
    cfg = AppConfig()
    bind(Cache({"server.port": "not-a-number", "feature.search.enabled": "maybe"}), cfg)
    assert cfg.server.port == 8080
    assert cfg.search_enabled is False


def test_relaxed_binding_is_used_for_lookups():
    @dataclass
    class Relaxed:
        enabled: bool = config_field("feature.search-enabled", default=False)

    cfg = Relaxed()
    bind(Cache({"feature.searchEnabled": "true"}), cfg)
    assert cfg.enabled is True


def test_unsupported_field_type_is_an_error():
    @dataclass
    class Bad:
        value: dict = config_field("k")  # type: ignore[type-arg]

    with pytest.raises(BindError, match="unsupported type"):
        bind(Cache[str](), Bad(value={}))


def test_target_must_be_a_dataclass_instance():
    for target in (AppConfig, object(), "text"):
        with pytest.raises(BindError, match="dataclass instance"):
            bind(Cache[str](), target)


class TestRegister:
    def make_ctx(self) -> tuple[Context, StubSource]:
        source = StubSource({"database.url": "postgres://one"})
        ctx = Context("app", profile="production")
        ctx.source_registry.register(source)
        return ctx, source

    def test_binds_initially_and_rebinds_on_refresh(self):
        ctx, source = self.make_ctx()
        cfg = AppConfig()

        binder = register(ctx, "app-config", cfg)
        assert isinstance(binder, Binder)
        assert cfg.database_url == "postgres://one"

        source.values = {"database.url": "postgres://two"}
        ctx.refresh()
        assert cfg.database_url == "postgres://two"

    def test_values_are_dropped_back_to_defaults_when_removed(self):
        ctx, source = self.make_ctx()
        cfg = AppConfig()
        register(ctx, "app-config", cfg)

        source.values = {"unrelated": "x"}
        ctx.refresh()
        assert cfg.database_url == "jdbc:h2:mem:testdb"

    def test_same_name_keeps_the_first_binder_and_does_not_bind_the_new_target(self):
        ctx, _ = self.make_ctx()
        first, second = AppConfig(), AppConfig()

        binder = register(ctx, "app-config", first)
        assert register(ctx, "app-config", second) is binder
        assert second.database_url == "jdbc:h2:mem:testdb"

    def test_name_held_by_something_else_is_an_error(self):
        ctx, _ = self.make_ctx()
        ctx.property_registry.register("taken", object())
        with pytest.raises(BindError, match="not a Binder"):
            register(ctx, "taken", AppConfig())

    def test_invalid_target_is_not_registered(self):
        ctx, _ = self.make_ctx()
        with pytest.raises(BindError):
            register(ctx, "bad", object())
        assert not ctx.property_registry.contains("bad")

    def test_one_provider_is_shared_per_context(self):
        ctx, _ = self.make_ctx()
        register(ctx, "one", AppConfig())
        register(ctx, "two", AppConfig())
        assert len(ctx.provider_registry.values()) == 1
        assert bind_module._providers[ctx] is ctx.provider_registry.values()[0]
