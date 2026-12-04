"""AWS Systems Manager Parameter Store source (``aws.ssm``).

Reads all parameters recursively under one or more path prefixes (with decryption for
``SecureString`` values), plus a legacy ``/.../config/{service}/{key}`` naming-convention
property alias. Mirrors Java's ``SsmSource``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from otto_config.aws import create_client
from otto_config.combined import CombinedPropertiesSource
from otto_config.configuration import (
    get_value_as_bool,
    get_value_as_string,
    get_value_as_string_or,
    split_list,
)
from otto_config.domain import PROPERTIES_KIND, Properties
from otto_config.events import SsmParameterChangeEvent
from otto_config.source import ChangeEvent, RawConfig, Source, register_source_factory
from otto_config.sources import file

if TYPE_CHECKING:
    from mypy_boto3_ssm import SSMClient

    from otto_config.context import Context

CLIENT_KEY = "ssm"
PATH_PREFIX_KEY = "otto.config.aws.ssm.path.prefix"
NOTIFICATIONS_ENABLED_KEY = "otto.config.aws.change.notifications.enabled"

_LEGACY_FORMAT = re.compile(r"^/[^/]+/[^/]+/([^/]+)/[^/]+/(.+)$")


class SsmSource(Source):
    """Loads :class:`~otto_config.domain.Properties` from the parameters under one path prefix."""

    def __init__(
        self,
        application_identifier: str,
        client: SSMClient,
        ssm_path_prefix: str,
        pull_refresh_enabled: bool = True,
        exclude_secrets: bool = False,
    ) -> None:
        super().__init__()
        self._application_identifier = application_identifier
        self._client = client
        self._ssm_path_prefix = ssm_path_prefix
        self._pull_refresh_enabled = pull_refresh_enabled
        self._exclude_secrets = exclude_secrets

    @property
    def kind(self) -> str:
        return PROPERTIES_KIND

    def empty(self) -> RawConfig:
        return Properties.empty()

    def has_secrets(self) -> bool:
        # May contain SecureString parameters.
        return True

    @property
    def pull_refresh_enabled(self) -> bool:
        return self._pull_refresh_enabled

    def on_changed(self, event: ChangeEvent) -> bool:
        return isinstance(event, SsmParameterChangeEvent) and event.parameter_name.startswith(
            self._ssm_path_prefix
        )

    def load(self) -> RawConfig:
        properties: dict[str, str] = {}
        try:
            paginator = self._client.get_paginator("get_parameters_by_path")
            for page in paginator.paginate(Path=self._ssm_path_prefix, WithDecryption=True, Recursive=True):
                for param in page.get("Parameters", []):
                    name = param.get("Name", "")
                    value = param.get("Value", "")
                    if self._exclude_secrets and param.get("Type") == "SecureString":
                        continue
                    properties[name] = value
                    self._add_service_level_property(properties, name, value)
        except Exception as e:
            raise RuntimeError(f"could not load otto config properties from SSM: {e}") from e
        return Properties(properties)

    def _add_service_level_property(self, properties: dict[str, str], name: str, value: str) -> None:
        if "/config/" not in name:
            return
        match = _LEGACY_FORMAT.match(name)
        if match is None:
            return
        service, key = match.groups()
        if service == self._application_identifier:
            properties[key] = value
        else:
            properties[f"{service}/{key}"] = value


def _create_source(ctx: Context) -> Source:
    if file.should_fallback(ctx):
        return file.FileSource.properties()

    ssm_path = get_value_as_string(ctx.configuration, f"{ctx.app_name}.{PATH_PREFIX_KEY}")
    if not ssm_path:
        ssm_path = get_value_as_string_or(ctx.configuration, PATH_PREFIX_KEY, "/")

    client = ctx.client_registry.register_if_absent(CLIENT_KEY, lambda: create_client("ssm"))
    pull_refresh_enabled = not get_value_as_bool(ctx.configuration, NOTIFICATIONS_ENABLED_KEY, False)

    return CombinedPropertiesSource(
        [
            SsmSource(ctx.app_name, client, path, pull_refresh_enabled, ctx.exclude_secrets)
            for path in split_list(ssm_path)
        ]
    )


register_source_factory("aws.ssm", _create_source)
