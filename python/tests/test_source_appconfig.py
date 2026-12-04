import json
from unittest.mock import MagicMock

import pytest

from conftest import bootstrap
from otto_config import ClientRegistry, ConfigurationProvider, Context, get_value_as_bool
from otto_config.domain import Properties
from otto_config.events import (
    AppConfigDeploymentEvent,
    SecretsManagerChangeEvent,
    SsmParameterChangeEvent,
    UnknownChangeEvent,
)
from otto_config.sources import appconfig


def stream(document: object) -> MagicMock:
    body = MagicMock()
    body.read.return_value = json.dumps(document).encode() if document is not None else b""
    return body


def make_client(*responses: object) -> MagicMock:
    client = MagicMock()
    client.start_configuration_session.return_value = {"InitialConfigurationToken": "token-0"}
    client.get_latest_configuration.side_effect = [
        {"NextPollConfigurationToken": f"token-{i + 1}", "Configuration": stream(doc)}
        for i, doc in enumerate(responses)
    ]
    return client


def properties_source(client: MagicMock, **kwargs) -> appconfig.AppConfigSource:
    return appconfig.AppConfigSource(
        "my-app",
        "properties",
        client,
        "properties",
        appconfig._parse_properties_bytes,
        Properties.empty,
        **kwargs,
    )


def test_loads_properties_profile_with_the_session_token_protocol():
    client = make_client({"properties": {"a": "1", "port": 80}}, {"properties": {"a": "2"}})
    source = properties_source(client)

    assert source.load().values() == {"a": "1", "port": "80"}
    assert source.load().values() == {"a": "2"}

    client.start_configuration_session.assert_called_once_with(
        ApplicationIdentifier="my-app",
        EnvironmentIdentifier="local",
        ConfigurationProfileIdentifier="properties",
    )
    tokens = [call.kwargs["ConfigurationToken"] for call in client.get_latest_configuration.call_args_list]
    assert tokens == ["token-0", "token-1"]


def test_empty_content_means_unchanged():
    source = properties_source(make_client(None))
    assert source.load().is_empty()


def test_missing_properties_key_yields_empty_properties():
    assert properties_source(make_client({"other": {}})).load().is_empty()


def test_session_start_failure_yields_empty_and_is_retried():
    client = make_client({"properties": {"a": "1"}})
    client.start_configuration_session.side_effect = [
        RuntimeError("denied"),
        {"InitialConfigurationToken": "t"},
    ]
    source = properties_source(client)

    assert source.load().is_empty()
    assert source.load().values() == {"a": "1"}


def test_get_latest_configuration_failure_raises_a_descriptive_error():
    client = make_client()
    client.get_latest_configuration.side_effect = RuntimeError("throttled")
    with pytest.raises(RuntimeError, match="configurationProfileIdentifier: properties.*throttled"):
        properties_source(client).load()


def test_unparseable_profile_raises_and_source_keeps_last_good_value():
    client = make_client({"properties": {"a": "1"}})
    bad = MagicMock()
    bad.read.return_value = b"{broken"
    client.get_latest_configuration.side_effect = [
        {"NextPollConfigurationToken": "t1", "Configuration": stream({"properties": {"a": "1"}})},
        {"NextPollConfigurationToken": "t2", "Configuration": bad},
    ]
    source = properties_source(client)
    assert source.get_or_load().values() == {"a": "1"}
    assert source.get_or_load(force_reload=True).values() == {"a": "1"}


def test_toggles_profile():
    client = make_client({"a": {"enabled": True}, "b": {"enabled": False}})
    source = appconfig.AppConfigSource(
        "my-app", "toggles", client, "toggles", appconfig._parse_toggles_bytes, appconfig.Toggles.empty
    )
    assert source.load().values() == {"a": True, "b": False}


class TestOnChanged:
    def source(self) -> appconfig.AppConfigSource:
        return properties_source(MagicMock())

    def test_matches_by_name(self):
        event = AppConfigDeploymentEvent(
            "aws.appconfig", "t", "id-1", "my-app", config_profile_name="properties"
        )
        assert self.source().on_changed(event)

    def test_other_application_name_does_not_match(self):
        event = AppConfigDeploymentEvent(
            "aws.appconfig", "t", "id-1", "other-app", config_profile_name="properties"
        )
        assert not self.source().on_changed(event)

    def test_other_profile_does_not_match(self):
        event = AppConfigDeploymentEvent(
            "aws.appconfig", "t", "id-1", "my-app", config_profile_name="toggles"
        )
        assert not self.source().on_changed(event)

    def test_events_without_names_are_trusted(self):
        # CloudTrail events carry IDs only; the EventBridge rule already filters on application.
        event = AppConfigDeploymentEvent("aws.appconfig", "t", application_id="abc", config_profile_id="def")
        assert self.source().on_changed(event)

    def test_other_event_types_are_ignored(self):
        assert not self.source().on_changed(UnknownChangeEvent("aws.s3", "x"))
        assert not self.source().on_changed(SsmParameterChangeEvent("aws.ssm", "x", "/a"))
        assert not self.source().on_changed(SecretsManagerChangeEvent("aws.secretsmanager", "x", "s"))


def test_factory_uses_the_pre_registered_client_and_pull_setting():
    client = make_client({"properties": {"a": "1"}}, {"t": {"enabled": True}})
    registry = ClientRegistry()
    registry.register(appconfig.CLIENT_KEY, client)

    ctx = Context(
        "my-app",
        profile="production",
        client_registry=registry,
        configuration=bootstrap(
            otto__config__sources__enabled="aws.appconfig.properties,aws.appconfig.toggles",
            otto__config__aws__change__notifications__enabled="false",
        ),
    )

    provider = ConfigurationProvider(ctx)
    assert provider.get_value("a") == "1"
    assert get_value_as_bool(provider, "t", False) is True
    assert all(source.pull_refresh_enabled for source in ctx.source_registry.values())
    client.start_configuration_session.assert_any_call(
        ApplicationIdentifier="my-app",
        EnvironmentIdentifier="local",
        ConfigurationProfileIdentifier="toggles",
    )


def test_event_driven_refresh_disables_pull_refresh():
    registry = ClientRegistry()
    registry.register(appconfig.CLIENT_KEY, MagicMock())
    ctx = Context(
        "my-app",
        profile="production",
        client_registry=registry,
        configuration=bootstrap(
            otto__config__sources__enabled="aws.appconfig.properties",
            otto__config__aws__change__notifications__enabled="true",
        ),
    )
    assert not ctx.source_registry.values()[0].pull_refresh_enabled
