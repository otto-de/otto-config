from unittest.mock import MagicMock

import hvac.exceptions
import pytest

from conftest import bootstrap
from otto_config import Cache, ClientRegistry, ConfigurationProvider, Context
from otto_config.sources import vault
from otto_config.sources.vault import VaultAuthenticator, VaultSource

DATA_PATH = "secret/data/app"
METADATA_PATH = "secret/metadata/app"


def kv(data: dict) -> dict:
    return {"data": {"data": data, "metadata": {}}}


def versions(**info: str) -> dict:
    return {"data": {"versions": {number: {"deletion_time": deleted} for number, deleted in info.items()}}}


class FakeVault:
    """Serves GET /v1/<path>[?version=n] from a dict, recording the requests."""

    def __init__(self, responses: dict):
        self.responses = responses
        self.requests: list[tuple[str, dict | None]] = []

    def get(self, url: str, params: dict | None = None):
        path = url.removeprefix("/v1/")
        self.requests.append((path, params))
        key = (path, (params or {}).get("version"))
        if key not in self.responses:
            raise hvac.exceptions.InvalidPath()
        response = self.responses[key]
        if isinstance(response, Exception):
            raise response
        return response


def client_for(responses: dict) -> tuple[MagicMock, FakeVault]:
    fake = FakeVault(responses)
    client = MagicMock()
    client.adapter.get.side_effect = fake.get
    return client, fake


class TestVaultSource:
    def test_merges_previous_versions_skipping_deleted_ones(self):
        client, fake = client_for(
            {
                (DATA_PATH, None): kv({"password": "v4", "user": "u"}),
                (METADATA_PATH, None): versions(**{"1": "", "2": "2024-01-01T00:00:00Z", "3": "", "4": ""}),
                (DATA_PATH, "3"): kv({"password": "v3"}),
                (DATA_PATH, "1"): kv({"password": "v1"}),
            }
        )
        source = VaultSource(client, DATA_PATH, previous_versions=2)

        assert source.load().values() == {"password": "v4,v3,v1", "user": "u"}
        assert [params for _, params in fake.requests if params] == [{"version": "3"}, {"version": "1"}]

    def test_previous_versions_are_capped(self):
        client, _ = client_for(
            {
                (DATA_PATH, None): kv({"k": "v3"}),
                (METADATA_PATH, None): versions(**{"1": "", "2": "", "3": ""}),
                (DATA_PATH, "2"): kv({"k": "v2"}),
            }
        )
        assert VaultSource(client, DATA_PATH, previous_versions=1).load().values() == {"k": "v3,v2"}

    def test_non_positive_previous_versions_only_reads_the_current_secret(self):
        client, fake = client_for({(DATA_PATH, None): kv({"k": "v"})})
        assert VaultSource(client, DATA_PATH, previous_versions=0).load().values() == {"k": "v"}
        assert [path for path, _ in fake.requests] == [DATA_PATH]

    def test_unknown_path_yields_empty(self):
        client, _ = client_for({})
        assert VaultSource(client, DATA_PATH).load().is_empty()

    def test_values_are_stringified(self):
        client, _ = client_for({(DATA_PATH, None): kv({"n": 5, "b": True})})
        assert VaultSource(client, DATA_PATH).load().values() == {"n": "5", "b": "true"}

    def test_forbidden_without_reauthentication_is_an_error(self):
        client, _ = client_for({(DATA_PATH, None): hvac.exceptions.Forbidden("denied")})
        with pytest.raises(RuntimeError, match="unable to get secrets from vault"):
            VaultSource(client, DATA_PATH).load()

    def test_reauthenticates_once_when_the_token_is_rejected(self):
        client = MagicMock()
        client.adapter.get.side_effect = [hvac.exceptions.Forbidden("expired"), kv({"k": "v"})]
        reauthenticate = MagicMock()

        assert VaultSource(client, DATA_PATH, 0, reauthenticate).load().values() == {"k": "v"}
        reauthenticate.assert_called_once_with()

    def test_failed_reauthentication_is_reported_without_a_retry_loop(self):
        client = MagicMock()
        client.adapter.get.side_effect = hvac.exceptions.Forbidden("expired")
        reauthenticate = MagicMock(side_effect=RuntimeError("login down"))

        with pytest.raises(RuntimeError, match="re-authentication failed: login down"):
            VaultSource(client, DATA_PATH, 0, reauthenticate).load()
        assert client.adapter.get.call_count == 1

    def test_still_forbidden_after_reauthentication_is_an_error(self):
        client = MagicMock()
        client.adapter.get.side_effect = hvac.exceptions.Forbidden("nope")
        reauthenticate = MagicMock()

        with pytest.raises(RuntimeError, match="unable to get secrets from vault"):
            VaultSource(client, DATA_PATH, 0, reauthenticate).load()
        assert reauthenticate.call_count == 1
        assert client.adapter.get.call_count == 2

    def test_has_secrets(self):
        assert VaultSource(MagicMock(), DATA_PATH).has_secrets()


class TestAuthenticator:
    def test_login_clears_the_old_token_first_and_requires_a_new_one(self):
        client = MagicMock()
        client.token = "expired"
        seen: list[object] = []

        def login(c: MagicMock) -> None:
            seen.append(c.token)
            c.token = "fresh"

        VaultAuthenticator(client, login).login()
        assert seen == [None]
        assert client.token == "fresh"

    def test_login_without_a_token_is_an_error(self):
        client = MagicMock()
        client.token = None
        with pytest.raises(RuntimeError, match="no client token"):
            VaultAuthenticator(client, lambda c: None).login()

    def test_login_failure_is_wrapped(self):
        def login(client: MagicMock) -> None:
            raise ValueError("bad credentials")

        with pytest.raises(RuntimeError, match="vault login failed: bad credentials"):
            VaultAuthenticator(MagicMock(), login).login()


class TestFactory:
    def config(self, **overrides: str):
        entries = {
            "otto__config__sources__enabled": "hashicorp.vault",
            "otto__config__hashicorp__vault__url": "http://vault:8200",
            "otto__config__hashicorp__vault__path": DATA_PATH,
            "otto__config__hashicorp__vault__auth__approle__role__id": "role",
            "otto__config__hashicorp__vault__auth__approle__secret__id": "secret",
        }
        entries.update(overrides)
        return bootstrap(**entries)

    def test_logs_in_with_approle_reads_secrets_and_reauthenticates(self, monkeypatch):
        clients: list[MagicMock] = []

        def new_client(url: str) -> MagicMock:
            client = MagicMock()
            client.token = None
            client.adapter.get.side_effect = [
                kv({"k": "v"}),
                versions(**{"1": ""}),
                hvac.exceptions.Forbidden("expired"),  # a later refresh hits an expired token
                kv({"k": "v2"}),
                versions(**{"1": ""}),
            ]

            def approle_login(role_id: str, secret_id: str) -> None:
                assert (role_id, secret_id) == ("role", "secret")
                client.token = f"token-{client.auth.approle.login.call_count}"

            client.auth.approle.login.side_effect = approle_login
            client.url = url
            clients.append(client)
            return client

        monkeypatch.setattr(vault.hvac, "Client", new_client)

        ctx = Context("app", profile="production", configuration=self.config())
        provider = ConfigurationProvider(ctx)

        assert len(clients) == 1
        assert clients[0].url == "http://vault:8200"
        assert provider.get_value("k") == "v"

        ctx.refresh()
        assert provider.get_value("k") == "v2"
        assert clients[0].auth.approle.login.call_count == 2  # initial login + re-authentication

    def test_pre_registered_client_is_used_without_login(self):
        client, _ = client_for(
            {(DATA_PATH, None): kv({"k": "v"}), (METADATA_PATH, None): versions(**{"1": ""})}
        )
        registry = ClientRegistry()
        registry.register(vault.CLIENT_KEY, client)
        ctx = Context("app", profile="production", client_registry=registry, configuration=self.config())

        assert ConfigurationProvider(ctx).get_value("k") == "v"
        client.auth.approle.login.assert_not_called()

    def test_multiple_paths_are_combined(self):
        client, _ = client_for(
            {
                ("secret/data/a", None): kv({"a": "1"}),
                ("secret/data/b", None): kv({"b": "2"}),
                ("secret/metadata/a", None): versions(),
                ("secret/metadata/b", None): versions(),
            }
        )
        registry = ClientRegistry()
        registry.register(vault.CLIENT_KEY, client)
        ctx = Context(
            "app",
            profile="production",
            client_registry=registry,
            configuration=self.config(otto__config__hashicorp__vault__path="secret/data/a, secret/data/b"),
        )
        assert ConfigurationProvider(ctx).properties() == {"a": "1", "b": "2"}

    @pytest.mark.parametrize(
        "missing",
        [
            "otto__config__hashicorp__vault__path",
            "otto__config__hashicorp__vault__url",
            "otto__config__hashicorp__vault__auth__approle__role__id",
            "otto__config__hashicorp__vault__auth__approle__secret__id",
        ],
    )
    def test_requires_path_url_and_credentials(self, missing):
        entries = self.config().properties()
        del entries[missing.replace("__", ".")]
        with pytest.raises(RuntimeError, match=missing.replace("__", ".")):
            Context("app", profile="production", configuration=Cache(entries))

    def test_falls_back_to_the_local_file_for_local_profiles(self, tmp_path, monkeypatch):
        (tmp_path / "properties.json").write_text('{"properties": {"from": "file"}}')
        monkeypatch.chdir(tmp_path)
        ctx = Context(
            "app", profile="local", configuration=bootstrap(otto__config__sources__enabled="hashicorp.vault")
        )
        assert ConfigurationProvider(ctx).get_value("from") == "file"
