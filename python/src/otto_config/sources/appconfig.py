"""AWS AppConfig source (``aws.appconfig.properties`` and ``aws.appconfig.toggles``).

Loads configuration through the AppConfig Data ``GetLatestConfiguration`` long-poll token
protocol, with a local JSON file fallback for local profiles. Mirrors Java's ``AppConfigSource``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from otto_config.aws import create_client
from otto_config.configuration import get_value_as_bool
from otto_config.domain import PROPERTIES_KIND, TOGGLES_KIND, Properties, Toggles
from otto_config.events import AppConfigDeploymentEvent
from otto_config.jsonutil import loads_preserving_numbers
from otto_config.source import ChangeEvent, RawConfig, Source, register_source_factory
from otto_config.sources import file

if TYPE_CHECKING:
    from mypy_boto3_appconfigdata import AppConfigDataClient

    from otto_config.context import Context

logger = logging.getLogger(__name__)

CLIENT_KEY = "appconfigdata"
NOTIFICATIONS_ENABLED_KEY = "otto.config.aws.change.notifications.enabled"

# Hardcoded to match the Java implementation (AppConfigSource.environmentIdentifier is "local").
ENVIRONMENT_IDENTIFIER = "local"


class AppConfigSource(Source):
    """Loads a :class:`RawConfig` from an AWS AppConfig configuration profile."""

    def __init__(
        self,
        application_identifier: str,
        configuration_profile_identifier: str,
        client: AppConfigDataClient,
        kind: str,
        parse: Callable[[bytes], RawConfig],
        empty: Callable[[], RawConfig],
        pull_refresh_enabled: bool = True,
    ) -> None:
        super().__init__()
        self._application_identifier = application_identifier
        self._configuration_profile_identifier = configuration_profile_identifier
        self._client = client
        self._kind = kind
        self._parse = parse
        self._empty = empty
        self._pull_refresh_enabled = pull_refresh_enabled
        self._configuration_token = ""

    @property
    def kind(self) -> str:
        return self._kind

    @property
    def pull_refresh_enabled(self) -> bool:
        return self._pull_refresh_enabled

    def empty(self) -> RawConfig:
        return self._empty()

    def on_changed(self, event: ChangeEvent) -> bool:
        if not isinstance(event, AppConfigDeploymentEvent):
            return False
        # AppConfig EventBridge events always carry application-id and configuration-profile-id
        # (AWS-generated IDs), but the names are absent in some schema versions. The identifiers
        # held here are the human-readable names used to start the session, so a direct ID
        # comparison never matches.
        #
        # Application match: compare by name if the event carries it; otherwise trust the
        # EventBridge rule, which already filters on application-id.
        app_matches = (
            self._application_identifier in (event.application_id, event.application_name)
            or event.application_name == ""
        )
        # Profile match: compare by name if the event carries it; otherwise accept all profiles
        # (GetLatestConfiguration returns empty content for unchanged profiles, making the extra
        # reload a cheap no-op).
        profile_matches = (
            self._configuration_profile_identifier in (event.config_profile_id, event.config_profile_name)
            or event.config_profile_name == ""
        )
        return app_matches and profile_matches

    def load(self) -> RawConfig:
        if not self._configuration_token:
            self._configuration_token = self._initialize_configuration_token()
        if not self._configuration_token:
            return self.empty()

        try:
            response = self._client.get_latest_configuration(ConfigurationToken=self._configuration_token)
        except Exception as e:
            raise RuntimeError(
                f"could not load configuration profile for applicationIdentifier: "
                f"{self._application_identifier}, environmentIdentifier: {ENVIRONMENT_IDENTIFIER}, "
                f"configurationProfileIdentifier: {self._configuration_profile_identifier}: {e}"
            ) from e

        self._configuration_token = response.get("NextPollConfigurationToken", "")

        content = response["Configuration"].read()
        if not content:
            return self.empty()

        try:
            return self._parse(content)
        except ValueError as e:
            raise ValueError(
                f"could not parse configuration profile for applicationIdentifier: "
                f"{self._application_identifier}, environmentIdentifier: {ENVIRONMENT_IDENTIFIER}, "
                f"configurationProfileIdentifier: {self._configuration_profile_identifier}: {e}"
            ) from e

    def _initialize_configuration_token(self) -> str:
        try:
            response = self._client.start_configuration_session(
                ApplicationIdentifier=self._application_identifier,
                EnvironmentIdentifier=ENVIRONMENT_IDENTIFIER,
                ConfigurationProfileIdentifier=self._configuration_profile_identifier,
            )
        except Exception:
            logger.warning(
                "could not start AppConfig session for %s/%s",
                self._application_identifier,
                self._configuration_profile_identifier,
                exc_info=True,
            )
            return ""
        return response.get("InitialConfigurationToken", "")


def _parse_properties_profile(obj: Any) -> RawConfig:
    # The "properties" profile is a JSON document with a top-level "properties" object; a missing
    # key yields empty properties rather than an error.
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    section = obj.get("properties")
    return Properties.empty() if section is None else Properties.from_obj(section)


def _parse_properties_bytes(data: bytes) -> RawConfig:
    return _parse_properties_profile(loads_preserving_numbers(data))


def _parse_toggles_bytes(data: bytes) -> RawConfig:
    return Toggles.from_obj(loads_preserving_numbers(data))


def _create_source(
    ctx: Context,
    profile_identifier: str,
    kind: str,
    section: str,
    parse_bytes: Callable[[bytes], RawConfig],
    parse_obj: Callable[[Any], RawConfig],
    empty: Callable[[], RawConfig],
) -> Source:
    if file.should_fallback(ctx):
        return file.FileSource(file.DEFAULT_FILE_NAME, section, kind, parse_obj, empty)

    client = ctx.client_registry.register_if_absent(CLIENT_KEY, lambda: create_client("appconfigdata"))
    pull_refresh_enabled = not get_value_as_bool(ctx.configuration, NOTIFICATIONS_ENABLED_KEY, False)
    return AppConfigSource(
        ctx.app_name, profile_identifier, client, kind, parse_bytes, empty, pull_refresh_enabled
    )


def _create_properties_source(ctx: Context) -> Source:
    return _create_source(
        ctx,
        "properties",
        PROPERTIES_KIND,
        "",
        _parse_properties_bytes,
        _parse_properties_profile,
        Properties.empty,
    )


def _create_toggles_source(ctx: Context) -> Source:
    return _create_source(
        ctx, "toggles", TOGGLES_KIND, "toggles", _parse_toggles_bytes, Toggles.from_obj, Toggles.empty
    )


register_source_factory("aws.appconfig.properties", _create_properties_source)
register_source_factory("aws.appconfig.toggles", _create_toggles_source)
