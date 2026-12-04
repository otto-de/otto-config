"""AWS Secrets Manager source (``aws.secrets``).

Reads both the ``AWSCURRENT`` and ``AWSPREVIOUS`` version stages of one or more secret ARNs and
tags each key with its version stage, so callers can observe in-flight secret rotations.
Mirrors Java's ``SecretsManagerSource`` / ``CombinedPropertySource``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from otto_config.aws import create_client
from otto_config.combined import CombinedPropertiesSource
from otto_config.configuration import get_value_as_bool, get_value_as_string, split_list
from otto_config.domain import PROPERTIES_KIND, Properties
from otto_config.events import SecretsManagerChangeEvent
from otto_config.source import ChangeEvent, RawConfig, Source, register_source_factory
from otto_config.sources import file

if TYPE_CHECKING:
    from mypy_boto3_secretsmanager import SecretsManagerClient

    from otto_config.context import Context

CLIENT_KEY = "secretsmanager"
SECRET_ARN_KEY = "otto.config.aws.secrets.arn"
NOTIFICATIONS_ENABLED_KEY = "otto.config.aws.change.notifications.enabled"

_VERSION_STAGES = ("AWSCURRENT", "AWSPREVIOUS")
_VERSION_SUFFIX = re.compile(r"_(AWSCURRENT|AWSPREVIOUS)$")


class SecretsManagerSource(Source):
    """Loads :class:`~otto_config.domain.Properties` from one secret, merging both version stages.

    Values of the current and previous version are joined as a comma-separated list per key.
    """

    def __init__(
        self, client: SecretsManagerClient, secret_arn: str, pull_refresh_enabled: bool = True
    ) -> None:
        super().__init__()
        self._client = client
        self._secret_arn = secret_arn
        self._pull_refresh_enabled = pull_refresh_enabled

    @property
    def kind(self) -> str:
        return PROPERTIES_KIND

    def empty(self) -> RawConfig:
        return Properties.empty()

    def has_secrets(self) -> bool:
        return True

    @property
    def pull_refresh_enabled(self) -> bool:
        return self._pull_refresh_enabled

    def on_changed(self, event: ChangeEvent) -> bool:
        if not isinstance(event, SecretsManagerChangeEvent):
            return False
        # The event's secretId may be the full ARN or just the secret name, so match if either
        # value contains the other.
        return event.secret_id in self._secret_arn or self._secret_arn in event.secret_id

    def load(self) -> RawConfig:
        entries: list[tuple[str, str]] = []
        try:
            for stage in _VERSION_STAGES:
                values, actual_stage = self._get_secret_value(stage)
                entries.extend((f"{key}_{actual_stage}", value) for key, value in values.items())
        except Exception as e:
            raise RuntimeError(f"could not load otto config properties from secrets manager: {e}") from e

        return Properties(_merge_entries_as_list_values(entries, lambda key: _VERSION_SUFFIX.sub("", key)))

    def _get_secret_value(self, version_stage: str) -> tuple[dict[str, str], str]:
        """Fetch the secret for a version stage; a stage that does not exist yields no values."""
        try:
            response = self._client.get_secret_value(SecretId=self._secret_arn, VersionStage=version_stage)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
                return {}, version_stage
            raise

        stages = response.get("VersionStages") or []
        actual_stage = stages[0] if stages else version_stage
        values = json.loads(response.get("SecretString") or "{}")
        if not isinstance(values, dict):
            raise ValueError("secret value is not a JSON object")
        return {str(k): str(v) for k, v in values.items()}, actual_stage


def _merge_entries_as_list_values(
    entries: list[tuple[str, str]], key_formatter: Callable[[str], str]
) -> dict[str, str]:
    """Group entries by ``key_formatter(key)``, ordered by (key, value), joining values with commas.

    Mirrors Java's ``PropertySource.mergeEntriesAsListValues``.
    """
    grouped: dict[str, list[str]] = {}
    for key, value in sorted(entries):
        grouped.setdefault(key_formatter(key), []).append(value)
    return {key: ",".join(values) for key, values in grouped.items()}


def _create_source(ctx: Context) -> Source:
    if file.should_fallback(ctx):
        return file.FileSource.properties()

    secret_arn = get_value_as_string(ctx.configuration, SECRET_ARN_KEY)
    if not secret_arn:
        raise ValueError(f"missing required configuration key: {SECRET_ARN_KEY}")

    client = ctx.client_registry.register_if_absent(CLIENT_KEY, lambda: create_client("secretsmanager"))
    pull_refresh_enabled = not get_value_as_bool(ctx.configuration, NOTIFICATIONS_ENABLED_KEY, False)

    return CombinedPropertiesSource(
        [SecretsManagerSource(client, arn, pull_refresh_enabled) for arn in split_list(secret_arn)]
    )


register_source_factory("aws.secrets", _create_source)
