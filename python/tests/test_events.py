import json
from unittest.mock import MagicMock

import pytest

from conftest import StubSource, bootstrap
from otto_config import ClientRegistry, Context
from otto_config import events as events_module
from otto_config.events import (
    AppConfigDeploymentEvent,
    Listener,
    SecretsManagerChangeEvent,
    SsmParameterChangeEvent,
    UnknownChangeEvent,
    parse,
)


def envelope(source: str, detail_type: str, detail: dict | None) -> str:
    document: dict = {"source": source, "detail-type": detail_type}
    if detail is not None:
        document["detail"] = detail
    return json.dumps(document)


def message(n: int, body: str | None) -> dict:
    result = {"MessageId": f"m{n}", "ReceiptHandle": f"r{n}"}
    if body is not None:
        result["Body"] = body
    return result


class TestParse:
    def test_appconfig_native_event(self):
        event = parse(
            envelope(
                "aws.appconfig",
                "AWS AppConfig Deployment Status",
                {
                    "application-id": "a1",
                    "application-name": "my-app",
                    "environment-id": "e1",
                    "environment-name": "prod",
                    "configuration-profile-id": "p1",
                    "configuration-profile-name": "properties",
                },
            )
        )
        assert event == AppConfigDeploymentEvent(
            "aws.appconfig",
            "AWS AppConfig Deployment Status",
            "a1",
            "my-app",
            "e1",
            "prod",
            "p1",
            "properties",
        )

    def test_appconfig_cloudtrail_event(self):
        event = parse(
            envelope(
                "aws.appconfig",
                "AWS API Call via CloudTrail",
                {
                    "requestParameters": {
                        "applicationId": "a1",
                        "environmentId": "e1",
                        "configurationProfileId": "p1",
                    },
                    "responseElements": {"configurationName": "properties"},
                },
            )
        )
        assert isinstance(event, AppConfigDeploymentEvent)
        assert (event.application_id, event.application_name) == ("a1", "")
        assert (event.environment_id, event.config_profile_id) == ("e1", "p1")
        assert event.config_profile_name == "properties"

    def test_secrets_manager_event(self):
        event = parse(
            envelope(
                "aws.secretsmanager", "AWS API Call via CloudTrail", {"requestParameters": {"secretId": "db"}}
            )
        )
        assert event == SecretsManagerChangeEvent("aws.secretsmanager", "AWS API Call via CloudTrail", "db")

    def test_ssm_event(self):
        event = parse(envelope("aws.ssm", "Parameter Store Change", {"name": "/a/b", "operation": "Update"}))
        assert event == SsmParameterChangeEvent("aws.ssm", "Parameter Store Change", "/a/b", "Update")

    def test_unknown_source_and_missing_detail(self):
        assert parse(envelope("aws.s3", "Object Created", None)) == UnknownChangeEvent(
            "aws.s3", "Object Created"
        )
        assert parse(envelope("aws.ssm", "x", None)) == SsmParameterChangeEvent("aws.ssm", "x")

    @pytest.mark.parametrize("body", ["{not json", "[]", '{"source": "aws.ssm", "detail": "text"}'])
    def test_invalid_messages(self, body):
        with pytest.raises(ValueError):
            parse(body)


class RecordingSource(StubSource):
    def __init__(self, matches: bool):
        super().__init__({"k": "v"})
        self.matches = matches
        self.events: list[object] = []

    def on_changed(self, event) -> bool:
        self.events.append(event)
        return self.matches


class TestListener:
    def test_dispatches_to_matching_sources_and_deletes_every_message(self):
        ctx = Context("app")
        matching, other = RecordingSource(True), RecordingSource(False)
        ctx.source_registry.register(matching)
        ctx.source_registry.register(other)

        client = MagicMock()
        client.receive_message.return_value = {
            "Messages": [
                message(1, envelope("aws.ssm", "x", {"name": "/a"})),
                message(2, "{poison"),
                message(3, None),
            ]
        }

        Listener(client, "https://queue", ctx).poll_and_refresh()

        client.receive_message.assert_called_once_with(
            QueueUrl="https://queue", WaitTimeSeconds=20, MaxNumberOfMessages=10
        )
        assert matching.loads == 1  # refreshed once, for the one parseable message
        assert other.loads == 0
        assert len(other.events) == 1
        client.delete_message_batch.assert_called_once_with(
            QueueUrl="https://queue",
            Entries=[{"Id": f"m{n}", "ReceiptHandle": f"r{n}"} for n in (1, 2, 3)],
        )

    def test_no_messages_means_nothing_to_delete(self):
        client = MagicMock()
        client.receive_message.return_value = {}
        Listener(client, "q", Context("app")).poll_and_refresh()
        client.delete_message_batch.assert_not_called()

    def test_receive_errors_are_swallowed(self):
        client = MagicMock()
        client.receive_message.side_effect = RuntimeError("network")
        Listener(client, "q", Context("app")).poll_and_refresh()
        client.delete_message_batch.assert_not_called()

    def test_delete_errors_are_swallowed(self):
        client = MagicMock()
        client.receive_message.return_value = {"Messages": [message(1, envelope("aws.s3", "x", None))]}
        client.delete_message_batch.side_effect = RuntimeError("network")
        Listener(client, "q", Context("app")).poll_and_refresh()


class TestFactory:
    def test_listener_requires_enabled_flag_and_queue_url(self):
        for entries in (
            {},
            {"otto__config__aws__change__notifications__enabled": "true"},
            {"otto__config__aws__change__notifications__queue__url": "https://q"},
            {
                "otto__config__aws__change__notifications__enabled": "false",
                "otto__config__aws__change__notifications__queue__url": "https://q",
            },
        ):
            ctx = Context("app", configuration=bootstrap(**entries))
            assert ctx._change_listeners == []

    def test_listener_is_created_and_context_polls_it(self):
        client = MagicMock()
        client.receive_message.return_value = {
            "Messages": [message(1, envelope("aws.ssm", "x", {"name": "/a"}))]
        }
        registry = ClientRegistry()
        registry.register(events_module.CLIENT_KEY, client)

        ctx = Context(
            "app",
            client_registry=registry,
            configuration=bootstrap(
                otto__config__aws__change__notifications__enabled="true",
                otto__config__aws__change__notifications__queue__url="https://q",
            ),
        )
        source = RecordingSource(True)
        ctx.source_registry.register(source)

        ctx.poll_and_refresh()

        assert isinstance(ctx._change_listeners[0], Listener)
        assert source.loads == 1
