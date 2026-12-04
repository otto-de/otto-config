"""Hashicorp Vault source (``hashicorp.vault``).

Reads a KV v2 secret path with AppRole or AWS-IAM authentication, optionally merging previous
secret versions as comma-joined values. Requires the ``hvac`` package (``pip install
otto-config[vault]``). Mirrors Java's ``VaultSource`` / ``VaultClient`` /
``VaultAuthenticatorFactory``.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

try:
    import hvac
    import hvac.exceptions
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "The Vault source requires the 'hvac' package; install it with: pip install otto-config[vault]"
    ) from e

from otto_config.aws import create_session
from otto_config.combined import CombinedPropertiesSource
from otto_config.configuration import (
    get_value_as_int,
    get_value_as_string,
    get_value_as_string_or,
    split_list,
)
from otto_config.context import Context
from otto_config.domain import PROPERTIES_KIND, Properties
from otto_config.source import RawConfig, Source, register_source_factory
from otto_config.sources import file

logger = logging.getLogger(__name__)

CLIENT_KEY = "vault"
AUTHENTICATOR_KEY = "vault.authenticator"

URL_KEY = "otto.config.hashicorp.vault.url"
PATH_KEY = "otto.config.hashicorp.vault.path"
PREV_VERSIONS_KEY = "otto.config.hashicorp.vault.prev.versions"
AUTH_TYPE_KEY = "otto.config.hashicorp.vault.auth.type"
APPROLE_ROLE_ID_KEY = "otto.config.hashicorp.vault.auth.approle.role.id"
APPROLE_SECRET_ID_KEY = "otto.config.hashicorp.vault.auth.approle.secret.id"
AWS_ROLE_NAME_KEY = "otto.config.hashicorp.vault.auth.aws.role.name"
AWS_ROLE_ARN_KEY = "otto.config.hashicorp.vault.auth.aws.role.arn"
AWS_HEADER_VALUE_KEY = "otto.config.hashicorp.vault.auth.aws.header.value"
AWS_REGION_KEY = "otto.config.hashicorp.vault.auth.aws.region"

_VAULT_LOGIN_SESSION = "vault-login-session"


class VaultSource(Source):
    """Loads :class:`~otto_config.domain.Properties` from a single Vault KV v2 secret path.

    ``previous_versions`` controls how many prior (non-deleted) secret versions are merged in as
    additional comma-joined values, to support zero-downtime secret rotation. ``reauthenticate``
    is called to obtain a fresh token when a read is rejected with 403 (e.g. because the token
    expired); the read is then retried once. It must install the new token on ``client``.
    """

    def __init__(
        self,
        client: hvac.Client,
        secret_path: str,
        previous_versions: int = 0,
        reauthenticate: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._client = client
        self._secret_path = secret_path
        self._previous_versions = previous_versions
        self._reauthenticate = reauthenticate

    @property
    def kind(self) -> str:
        return PROPERTIES_KIND

    def empty(self) -> RawConfig:
        return Properties.empty()

    def has_secrets(self) -> bool:
        return True

    def load(self) -> RawConfig:
        try:
            secrets = _secret_data_strings(self._read(self._secret_path))
            if not secrets:
                return self.empty()
            return Properties(self._append_versions(secrets))
        except Exception as e:
            raise RuntimeError(f"unable to get secrets from vault: {e}") from e

    def _read(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any] | None:
        """Read ``path``, re-authenticating and retrying once if Vault rejects the token."""
        try:
            return self._read_once(path, params)
        except hvac.exceptions.Forbidden as forbidden:
            if self._reauthenticate is None:
                raise
            try:
                self._reauthenticate()
            except Exception as login_error:
                raise RuntimeError(f"{forbidden} (re-authentication failed: {login_error})") from forbidden
            return self._read_once(path, params)

    def _read_once(self, path: str, params: dict[str, str] | None) -> dict[str, Any] | None:
        try:
            response = self._client.adapter.get(f"/v1/{path}", params=params)
        except hvac.exceptions.InvalidPath:
            return None
        return response if isinstance(response, dict) else None

    def _append_versions(self, secrets: dict[str, str]) -> dict[str, str]:
        """Merge the values of up to ``previous_versions`` prior versions as comma-joined lists."""
        merged = dict(secrets)
        for version in self._get_previous_versions():
            previous = _secret_data_strings(self._read(self._secret_path, {"version": str(version)}))
            for key, value in previous.items():
                merged[key] = f"{merged[key]},{value}" if key in merged else value
        return merged

    def _get_previous_versions(self) -> list[int]:
        """Non-deleted versions from the secret's metadata, newest first, skipping the current one."""
        if self._previous_versions <= 0:
            return []

        metadata = self._read(self._secret_path.replace("/data/", "/metadata/", 1))
        data = (metadata or {}).get("data")
        raw_versions = data.get("versions") if isinstance(data, dict) else None
        if not isinstance(raw_versions, dict):
            return []

        versions: list[int] = []
        for key, info in raw_versions.items():
            try:
                number = int(key)
            except ValueError:
                continue
            if isinstance(info, dict) and not info.get("deletion_time"):
                versions.append(number)

        versions.sort(reverse=True)
        return versions[1 : 1 + self._previous_versions]


def _secret_data_strings(secret: dict[str, Any] | None) -> dict[str, str]:
    """Extract the KV v2 ``data`` map of a secret response as strings."""
    outer = (secret or {}).get("data")
    inner = outer.get("data") if isinstance(outer, dict) else None
    if not isinstance(inner, dict):
        return {}
    return {str(key): _to_text(value) for key, value in inner.items()}


def _to_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class VaultAuthenticator:
    """Logs the shared Vault client in, and again when its token expires.

    Login is serialised so that concurrent sources do not race on the client's token.
    """

    def __init__(self, client: hvac.Client, login: Callable[[hvac.Client], Any]) -> None:
        self._client = client
        self._login = login
        self._lock = threading.Lock()

    def login(self) -> None:
        with self._lock:
            # The expired token must not be sent along with the login request.
            self._client.token = None
            try:
                self._login(self._client)
            except Exception as e:
                raise RuntimeError(f"vault login failed: {e}") from e
            if not self._client.token:
                raise RuntimeError("vault login returned no client token")


def _approle_login(ctx: Context) -> Callable[[hvac.Client], Any]:
    role_id = get_value_as_string(ctx.configuration, APPROLE_ROLE_ID_KEY)
    if not role_id:
        raise ValueError(f"missing required configuration key: {APPROLE_ROLE_ID_KEY}")
    secret_id = get_value_as_string(ctx.configuration, APPROLE_SECRET_ID_KEY)
    if not secret_id:
        raise ValueError(f"missing required configuration key: {APPROLE_SECRET_ID_KEY}")

    def login(client: hvac.Client) -> Any:
        return client.auth.approle.login(role_id=role_id, secret_id=secret_id)

    return login


def _aws_login(ctx: Context) -> Callable[[hvac.Client], Any]:
    configuration = ctx.configuration
    role_name = get_value_as_string_or(configuration, AWS_ROLE_NAME_KEY, "") or None
    role_arn = get_value_as_string_or(configuration, AWS_ROLE_ARN_KEY, "")
    header_value = get_value_as_string_or(configuration, AWS_HEADER_VALUE_KEY, "") or None
    configured_region = get_value_as_string_or(configuration, AWS_REGION_KEY, "")

    def login(client: hvac.Client) -> Any:
        session = create_session(configured_region or None)
        region = configured_region or session.region_name
        if not region:
            raise ValueError(f"unable to determine AWS region for Vault AWS auth; set {AWS_REGION_KEY}")

        access_key: str | None
        secret_key: str | None
        session_token: str | None
        if role_arn:
            assumed = session.client("sts").assume_role(
                RoleArn=role_arn, RoleSessionName=_VAULT_LOGIN_SESSION
            )["Credentials"]
            access_key, secret_key, session_token = (
                assumed["AccessKeyId"],
                assumed["SecretAccessKey"],
                assumed["SessionToken"],
            )
        else:
            credentials = session.get_credentials()
            if credentials is None:
                raise ValueError("unable to find AWS credentials for Vault AWS auth")
            frozen = credentials.get_frozen_credentials()
            access_key, secret_key = frozen.access_key, frozen.secret_key
            session_token = frozen.token

        return client.auth.aws.iam_login(
            access_key=access_key,
            secret_key=secret_key,
            session_token=session_token,
            header_value=header_value,
            role=role_name,
            region=region,
        )

    return login


def _new_authenticated_client(ctx: Context) -> hvac.Client:
    url = get_value_as_string(ctx.configuration, URL_KEY)
    if not url:
        raise ValueError(f"missing required configuration key: {URL_KEY}")

    client = hvac.Client(url=url)

    auth_type = get_value_as_string_or(ctx.configuration, AUTH_TYPE_KEY, "approle").strip().lower()
    login = _aws_login(ctx) if auth_type == "aws" else _approle_login(ctx)

    authenticator = VaultAuthenticator(client, login)
    authenticator.login()

    ctx.client_registry.register(AUTHENTICATOR_KEY, authenticator)
    return client


def _create_source(ctx: Context) -> Source:
    if file.should_fallback(ctx):
        return file.FileSource.properties()

    secret_path = get_value_as_string(ctx.configuration, PATH_KEY)
    if not secret_path:
        raise ValueError(f"missing required configuration key: {PATH_KEY}")

    client = ctx.client_registry.register_if_absent(CLIENT_KEY, lambda: _new_authenticated_client(ctx))
    # Absent when the caller pre-registered their own client.
    authenticator = ctx.client_registry.get(AUTHENTICATOR_KEY)
    reauthenticate = authenticator.login if isinstance(authenticator, VaultAuthenticator) else None

    previous_versions = get_value_as_int(ctx.configuration, PREV_VERSIONS_KEY, 1)

    return CombinedPropertiesSource(
        [VaultSource(client, path, previous_versions, reauthenticate) for path in split_list(secret_path)]
    )


register_source_factory("hashicorp.vault", _create_source)
