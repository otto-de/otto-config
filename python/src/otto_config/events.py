"""Event-driven refresh: parse EventBridge notifications delivered via SQS and refresh sources.

The listener registers itself as a change-listener factory and is activated when
``otto.config.aws.change.notifications.enabled`` is ``true`` and
``otto.config.aws.change.notifications.queue.url`` is set. Mirrors Java's
``AwsChangeEventListener`` / ``ChangeEventParser``.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from otto_config.aws import create_client
from otto_config.configuration import get_value_as_bool, get_value_as_string_or
from otto_config.listeners import register_change_listener_factory

if TYPE_CHECKING:
    from mypy_boto3_sqs import SQSClient
    from mypy_boto3_sqs.type_defs import DeleteMessageBatchRequestEntryTypeDef

    from otto_config.context import Context

logger = logging.getLogger(__name__)

CLIENT_KEY = "sqs"
NOTIFICATIONS_ENABLED_KEY = "otto.config.aws.change.notifications.enabled"
QUEUE_URL_KEY = "otto.config.aws.change.notifications.queue.url"

_CLOUDTRAIL_DETAIL_TYPE = "AWS API Call via CloudTrail"


@dataclass(frozen=True)
class AppConfigDeploymentEvent:
    """An AWS AppConfig configuration profile has a new deployment."""

    event_source: str
    detail_type: str
    application_id: str = ""
    application_name: str = ""
    environment_id: str = ""
    environment_name: str = ""
    config_profile_id: str = ""
    config_profile_name: str = ""


@dataclass(frozen=True)
class SecretsManagerChangeEvent:
    """An AWS Secrets Manager secret changed."""

    event_source: str
    detail_type: str
    secret_id: str = ""


@dataclass(frozen=True)
class SsmParameterChangeEvent:
    """An AWS SSM parameter changed."""

    event_source: str
    detail_type: str
    parameter_name: str = ""
    operation: str = ""


@dataclass(frozen=True)
class UnknownChangeEvent:
    """An EventBridge event from an unrecognised source."""

    event_source: str
    detail_type: str


ParsedEvent = (
    AppConfigDeploymentEvent | SecretsManagerChangeEvent | SsmParameterChangeEvent | UnknownChangeEvent
)


def parse(message_body: str | bytes) -> ParsedEvent:
    """Decode an EventBridge notification into the matching change event.

    Unrecognised sources yield an :class:`UnknownChangeEvent`; malformed JSON raises
    :class:`ValueError`. Mirrors Java's ``ChangeEventParser.parse``.
    """
    envelope = json.loads(message_body)
    if not isinstance(envelope, dict):
        raise ValueError("EventBridge notification is not a JSON object")

    source = _string_at(envelope, "source")
    detail_type = _string_at(envelope, "detail-type")
    detail = envelope.get("detail")
    if detail is None:
        detail = {}
    if not isinstance(detail, dict):
        raise ValueError("EventBridge notification detail is not a JSON object")

    if source == "aws.appconfig":
        return _parse_appconfig_event(source, detail_type, detail)
    if source == "aws.secretsmanager":
        # Secrets Manager events arrive via CloudTrail; the secret identifier is nested under
        # detail.requestParameters.secretId.
        return SecretsManagerChangeEvent(
            source, detail_type, _string_at(_dict_at(detail, "requestParameters"), "secretId")
        )
    if source == "aws.ssm":
        return SsmParameterChangeEvent(
            source, detail_type, _string_at(detail, "name"), _string_at(detail, "operation")
        )
    return UnknownChangeEvent(source, detail_type)


def _parse_appconfig_event(source: str, detail_type: str, detail: dict[str, Any]) -> AppConfigDeploymentEvent:
    # Regions that support native AppConfig EventBridge events use detail-type
    # "AWS AppConfig Deployment Status" with top-level fields. Other regions (e.g. eu-central-1)
    # deliver CloudTrail management events, where the IDs are nested under requestParameters /
    # responseElements, and the application name is not available.
    if detail_type == _CLOUDTRAIL_DETAIL_TYPE:
        params = _dict_at(detail, "requestParameters")
        response = _dict_at(detail, "responseElements")
        return AppConfigDeploymentEvent(
            event_source=source,
            detail_type=detail_type,
            application_id=_string_at(params, "applicationId"),
            environment_id=_string_at(params, "environmentId"),
            config_profile_id=_string_at(params, "configurationProfileId"),
            config_profile_name=_string_at(response, "configurationName"),
        )
    return AppConfigDeploymentEvent(
        event_source=source,
        detail_type=detail_type,
        application_id=_string_at(detail, "application-id"),
        application_name=_string_at(detail, "application-name"),
        environment_id=_string_at(detail, "environment-id"),
        environment_name=_string_at(detail, "environment-name"),
        config_profile_id=_string_at(detail, "configuration-profile-id"),
        config_profile_name=_string_at(detail, "configuration-profile-name"),
    )


def _dict_at(mapping: dict[str, Any], key: str) -> dict[str, Any]:
    value = mapping.get(key)
    return value if isinstance(value, dict) else {}


def _string_at(mapping: dict[str, Any], key: str) -> str:
    value = mapping.get(key)
    return value if isinstance(value, str) else ""


class Listener:
    """Polls an SQS queue for EventBridge change notifications and refreshes matching sources."""

    def __init__(self, client: SQSClient, queue_url: str, ctx: Context) -> None:
        self._client = client
        self._queue_url = queue_url
        self._ctx = ctx

    def poll_and_refresh(self) -> None:
        """Receive up to 10 messages (20s long poll), dispatch each and delete all of them.

        Every received message is deleted, including unrecognised or unparseable ones (poison-pill
        safe); genuine retries are covered by the safety-net polling refresh.
        """
        try:
            messages = self._client.receive_message(
                QueueUrl=self._queue_url, WaitTimeSeconds=20, MaxNumberOfMessages=10
            ).get("Messages", [])
        except Exception:
            logger.exception("error receiving SQS messages from %s", self._queue_url)
            return
        if not messages:
            return

        to_delete: list[DeleteMessageBatchRequestEntryTypeDef] = []
        for message in messages:
            body = message.get("Body")
            if body is not None:
                try:
                    event = parse(body)
                except ValueError:
                    logger.exception(
                        "failed to process SQS message %s, discarding to avoid poison-pill loop",
                        message.get("MessageId"),
                    )
                else:
                    self._dispatch(event)
            to_delete.append({"Id": message["MessageId"], "ReceiptHandle": message["ReceiptHandle"]})

        try:
            self._client.delete_message_batch(QueueUrl=self._queue_url, Entries=to_delete)
        except Exception:
            logger.exception("error deleting SQS messages from %s", self._queue_url)

    def _dispatch(self, event: ParsedEvent) -> None:
        any_match = False
        for source in self._ctx.source_registry.values():
            if source.on_changed(event):
                source.refresh()
                any_match = True
        if not any_match:
            logger.debug(
                "no registered source matched event source=%s detail-type=%s",
                event.event_source,
                event.detail_type,
            )


def _create_listener(ctx: Context) -> Listener | None:
    enabled = get_value_as_bool(ctx.configuration, NOTIFICATIONS_ENABLED_KEY, False)
    queue_url = get_value_as_string_or(ctx.configuration, QUEUE_URL_KEY, "")
    if not enabled or not queue_url:
        return None
    client = ctx.client_registry.register_if_absent(CLIENT_KEY, lambda: create_client("sqs"))
    return Listener(client, queue_url, ctx)


register_change_listener_factory(_create_listener)
