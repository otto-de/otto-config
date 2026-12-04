from conftest import StubSource, bootstrap
from otto_config import (
    Cache,
    ConfigurationProvider,
    Context,
    Provider,
    Refreshable,
    get_value_as_bool,
    register_refreshable_property,
    register_refreshable_property_version,
)


class TestConfigurationProvider:
    def test_aggregates_properties_and_toggles_only(self, ctx):
        props = StubSource({"a": "1"})
        toggles = StubSource({"flag": True, "off": False}, kind="toggles")
        other = StubSource({"x": "1"}, kind="custom")
        ctx.source_registry.register(other)

        provider = ConfigurationProvider(ctx, props, toggles)

        assert provider.properties() == {"a": "1", "flag": "true", "off": "false"}
        assert get_value_as_bool(provider, "flag", False) is True
        assert get_value_as_bool(provider, "off", True) is False

    def test_refresh_reloads_but_refresh_in_place_does_not(self, ctx):
        source = StubSource({"a": "1"})
        provider = ConfigurationProvider(ctx, source)
        assert source.loads == 1

        source.values = {"a": "2"}
        provider.refresh_in_place()
        assert provider.get_value("a") == "1"
        assert source.loads == 1

        provider.refresh()
        assert provider.get_value("a") == "2"
        assert source.loads == 2

    def test_secrets_are_excluded_when_the_context_says_so(self):
        ctx = Context("app", exclude_secrets=True)
        provider = ConfigurationProvider(ctx, StubSource({"a": "1"}), StubSource({"s": "x"}, secrets=True))
        assert provider.properties() == {"a": "1"}

    def test_add_source_registers_and_refreshes(self, ctx):
        provider = ConfigurationProvider(ctx)
        assert provider.is_empty()
        provider.add_source(StubSource({"a": "1"}))
        assert provider.get_value("a") == "1"
        assert len(ctx.source_registry.values()) == 1

    def test_as_map_is_a_copy(self, ctx):
        provider = ConfigurationProvider(ctx, StubSource({"a": "1"}))
        provider.as_map()["a"] = "changed"
        assert provider.get_value("a") == "1"

    def test_keys_are_normalized_and_relaxed_bound(self, ctx):
        provider = ConfigurationProvider(ctx, StubSource({"/svc/db_url": "u"}))
        assert provider.get_value("svc.db.url") == "u"

    def test_context_refresh_reaches_registered_providers(self, ctx):
        source = StubSource({"a": "1"})
        provider = ConfigurationProvider(ctx, source)
        source.values = {"a": "2"}
        ctx.refresh()
        assert provider.get_value("a") == "2"

    def test_custom_provider_transform_and_filter(self, ctx):
        ctx.source_registry.register(StubSource({"n": "5"}))
        provider = Provider(ctx, [], ["properties"], lambda v: int(v) * 2, False)
        assert provider.get_value("n") == 10


class TestContext:
    def test_local_profiles(self):
        assert Context("a").is_local_profile()
        for profile in ("local", "LOCAL", "test", "integration-test"):
            assert Context("a", profile=profile).is_local_profile()
        assert not Context("a", profile="production").is_local_profile()
        assert not Context.from_app_name("a").is_local_profile()

    def test_poll_and_refresh_is_a_noop_without_listeners(self, ctx):
        source = StubSource({"a": "1"})
        provider = ConfigurationProvider(ctx, source)
        source.values = {"a": "2"}
        ctx.poll_and_refresh()
        assert provider.get_value("a") == "1"

    def test_poll_and_refresh_polls_listeners_then_refreshes_in_place(self, ctx):
        source = StubSource({"a": "1"})
        provider = ConfigurationProvider(ctx, source)
        polled: list[str] = []

        class Listener:
            def poll_and_refresh(self) -> None:
                polled.append("polled")
                source.refresh()  # what a listener does when an event matches a source

        source.values = {"a": "2"}
        ctx._change_listeners = [Listener()]
        ctx.poll_and_refresh()

        assert polled == ["polled"]
        assert provider.get_value("a") == "2"
        assert source.loads == 2  # in-place aggregation did not reload again

    def test_configuration_can_be_replaced(self, ctx):
        ctx.configuration = Cache({"a": "1"})
        assert ctx.configuration.get_value("a") == "1"

    def test_from_configuration(self):
        ctx = Context.from_configuration("app", "test", bootstrap(a="1"))
        assert (ctx.app_name, ctx.profile, ctx.configuration.get_value("a")) == ("app", "test", "1")


class TestProperties:
    def test_refreshable_property_tracks_configuration(self):
        config = Cache({"port": "8080"})
        ctx = Context("app", configuration=config)

        port = register_refreshable_property(ctx, "port", int)
        assert port.value == 8080
        assert port.key == "port"

        config.set_properties({"port": "9090"})
        ctx.refresh()
        assert port.value == 9090

    def test_property_is_empty_when_missing_or_unconvertible(self):
        ctx = Context("app", configuration=Cache({"port": "abc"}))
        assert register_refreshable_property(ctx, "port", int).is_empty()
        assert register_refreshable_property(ctx, "missing", str).is_empty()

    def test_registration_is_idempotent(self):
        ctx = Context("app", configuration=Cache({"k": "v"}))
        assert register_refreshable_property(ctx, "k") is register_refreshable_property(ctx, "k")

    def test_property_version(self):
        config = Cache({"secret": "new,old"})
        ctx = Context("app", configuration=config)

        version = register_refreshable_property_version(ctx, "secret")
        assert (version.current, version.previous) == ("new", "old")
        assert version.versions() == ["new", "old"]

        config.set_properties({"secret": "newer"})
        ctx.refresh()
        assert (version.current, version.previous) == ("newer", None)

        config.set_properties({})
        ctx.refresh()
        assert version.is_empty()
        assert version.current is None

    def test_refresh_in_place_defaults_to_refresh(self):
        class Counter(Refreshable):
            count = 0

            def refresh(self) -> None:
                self.count += 1

        counter = Counter()
        ctx = Context("app")
        ctx.property_registry.register("counter", counter)
        ctx.property_registry.refresh_in_place()
        assert counter.count == 1
