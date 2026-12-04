import pytest

from conftest import StubSource, bootstrap
from otto_config import (
    Context,
    aggregate,
    discover_sources,
    register_source_factory,
)
from otto_config.source import SourceRegistry, source_factory


class TestSourceCaching:
    def test_loads_once_then_serves_from_cache(self):
        source = StubSource({"a": "1"})
        assert source.get_or_load().values() == {"a": "1"}
        source.get_or_load()
        assert source.loads == 1

    def test_force_reload_reloads(self):
        source = StubSource({"a": "1"})
        source.get_or_load()
        source.values = {"a": "2"}
        assert source.get_or_load(force_reload=True).values() == {"a": "2"}
        assert source.loads == 2

    def test_refresh_forces_a_reload(self):
        source = StubSource({"a": "1"})
        source.refresh()
        source.refresh()
        assert source.loads == 2

    def test_load_error_falls_back_to_last_known_good_value(self):
        source = StubSource({"a": "1"})
        source.get_or_load()
        source.fail = True
        assert source.get_or_load(force_reload=True).values() == {"a": "1"}

    def test_empty_load_result_does_not_replace_the_cache(self):
        source = StubSource({"a": "1"})
        source.get_or_load()
        source.values = {}
        assert source.get_or_load(force_reload=True).values() == {"a": "1"}

    def test_empty_when_never_loaded_successfully(self):
        source = StubSource(fail=True)
        assert source.get_or_load().is_empty()

    def test_empty_cache_is_retried_on_next_access(self):
        source = StubSource(fail=True)
        source.get_or_load()
        source.fail = False
        source.values = {"a": "1"}
        assert source.get_or_load().values() == {"a": "1"}


class TestAggregate:
    def test_first_source_wins_on_collisions(self):
        first, second = StubSource({"a": "first"}), StubSource({"a": "second", "b": "2"})
        assert aggregate([first, second], str, False, True, False) == {"a": "first", "b": "2"}

    def test_exclude_secrets(self):
        public, secret = StubSource({"a": "1"}), StubSource({"s": "x"}, secrets=True)
        assert aggregate([public, secret], str, False, True, True) == {"a": "1"}
        assert aggregate([public, secret], str, False, True, False) == {"a": "1", "s": "x"}

    def test_normalize_keys_adds_dotted_aliases(self):
        source = StubSource({"/svc/some_key": "v", "other/key": "w"})
        result = aggregate([source], str, True, True, False)
        assert result["svc.some.key"] == "v"
        assert result["other.key"] == "w"
        assert result["/svc/some_key"] == "v"

    def test_normalized_alias_never_overrides_an_existing_key(self):
        source = StubSource({"a.b": "exact", "a_b": "alias"})
        assert aggregate([source], str, True, True, False)["a.b"] == "exact"

    def test_transform_is_applied(self):
        source = StubSource({"a": "1"})
        assert aggregate([source], int, False, True, False) == {"a": 1}


def test_source_registry_filters_by_kind():
    props, toggles = StubSource(), StubSource(kind="toggles")
    registry = SourceRegistry([props, toggles])
    assert registry.filter_by_kind(["toggles"]) == [toggles]
    assert registry.filter_by_kind(["properties", "toggles"]) == [props, toggles]
    assert registry.filter_by_kind(["other"]) == []


class TestDiscovery:
    def test_enabled_sources_are_created_in_declaration_order(self):
        register_source_factory("test.first", lambda ctx: StubSource({"which": "first"}))
        register_source_factory("test.second", lambda ctx: StubSource({"which": "second"}))

        ctx = Context(
            "app",
            configuration=bootstrap(otto__config__sources__enabled="test.second, test.first,test.unknown"),
        )

        assert [s.get_or_load().values()["which"] for s in ctx.source_registry.values()] == [
            "second",
            "first",
        ]

    def test_decorator_registration(self):
        @source_factory("test.decorated")
        def create(ctx: Context) -> StubSource:
            return StubSource({"app": ctx.app_name})

        ctx = Context("my-app", configuration=bootstrap(otto__config__sources__enabled="test.decorated"))
        assert ctx.source_registry.values()[0].get_or_load().values() == {"app": "my-app"}

    def test_factory_failure_names_the_source(self):
        def broken(ctx: Context) -> StubSource:
            raise ValueError("boom")

        register_source_factory("test.broken", broken)
        ctx = Context("app")
        ctx.configuration = bootstrap(otto__config__sources__enabled="test.broken")
        with pytest.raises(RuntimeError, match="test.broken.*boom"):
            discover_sources(ctx)

    def test_nothing_enabled_means_no_sources(self):
        assert Context("app").source_registry.values() == []
