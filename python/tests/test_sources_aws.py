import json
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from conftest import bootstrap
from otto_config import Cache, ClientRegistry, ConfigurationProvider, Context
from otto_config.events import SecretsManagerChangeEvent, SsmParameterChangeEvent
from otto_config.sources import s3_toggles, secrets_manager, ssm


def paginated(*pages: dict) -> MagicMock:
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value = list(pages)
    return client


class TestSsm:
    def test_loads_parameters_recursively_with_decryption(self):
        client = paginated(
            {"Parameters": [{"Name": "/app/db/url", "Value": "u", "Type": "String"}]},
            {"Parameters": [{"Name": "/app/db/password", "Value": "p", "Type": "SecureString"}]},
        )
        source = ssm.SsmSource("my-app", client, "/app")

        assert source.load().values() == {"/app/db/url": "u", "/app/db/password": "p"}
        client.get_paginator.assert_called_once_with("get_parameters_by_path")
        client.get_paginator.return_value.paginate.assert_called_once_with(
            Path="/app", WithDecryption=True, Recursive=True
        )

    def test_secure_strings_can_be_excluded(self):
        client = paginated(
            {
                "Parameters": [
                    {"Name": "/a", "Value": "1", "Type": "String"},
                    {"Name": "/b", "Value": "2", "Type": "SecureString"},
                ]
            }
        )
        source = ssm.SsmSource("my-app", client, "/", exclude_secrets=True)
        assert source.load().values() == {"/a": "1"}

    def test_legacy_config_naming_convention_adds_service_aliases(self):
        client = paginated(
            {
                "Parameters": [
                    {"Name": "/team/stage/my-app/config/db.url", "Value": "own"},
                    {"Name": "/team/stage/other-app/config/db.url", "Value": "foreign"},
                    {"Name": "/team/stage/my-app/other/ignored", "Value": "x"},
                ]
            }
        )
        values = ssm.SsmSource("my-app", client, "/team").load().values()

        assert values["db.url"] == "own"
        assert values["other-app/db.url"] == "foreign"
        assert "ignored" not in values

    def test_failure_is_wrapped(self):
        client = MagicMock()
        client.get_paginator.return_value.paginate.side_effect = RuntimeError("denied")
        with pytest.raises(RuntimeError, match="could not load otto config properties from SSM.*denied"):
            ssm.SsmSource("a", client, "/").load()

    def test_on_changed_matches_by_path_prefix(self):
        source = ssm.SsmSource("a", MagicMock(), "/team/stage")
        assert source.on_changed(SsmParameterChangeEvent("aws.ssm", "t", "/team/stage/x"))
        assert not source.on_changed(SsmParameterChangeEvent("aws.ssm", "t", "/other/x"))
        assert source.has_secrets()

    def test_factory_prefers_the_app_specific_prefix_and_splits_lists(self):
        client = paginated({"Parameters": [{"Name": "/p", "Value": "v"}]})
        registry = ClientRegistry()
        registry.register(ssm.CLIENT_KEY, client)
        ctx = Context(
            "my-app",
            profile="production",
            client_registry=registry,
            configuration=Cache(
                {
                    "otto.config.sources.enabled": "aws.ssm",
                    "otto.config.aws.ssm.path.prefix": "/ignored",
                    "my-app.otto.config.aws.ssm.path.prefix": "/one, /two",
                }
            ),
        )
        ConfigurationProvider(ctx)

        paths = [call.kwargs["Path"] for call in client.get_paginator.return_value.paginate.call_args_list]
        assert sorted(paths) == ["/one", "/two"]


class TestSecretsManager:
    def client(self, current: dict | None, previous: dict | None) -> MagicMock:
        def get_secret_value(SecretId: str, VersionStage: str):
            secret = current if VersionStage == "AWSCURRENT" else previous
            if secret is None:
                raise ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "GetSecretValue")
            return {"SecretString": json.dumps(secret), "VersionStages": [VersionStage]}

        client = MagicMock()
        client.get_secret_value.side_effect = get_secret_value
        return client

    def test_merges_current_and_previous_versions_as_lists(self):
        source = secrets_manager.SecretsManagerSource(
            self.client({"password": "new", "user": "u"}, {"password": "old"}), "arn:secret"
        )
        assert source.load().values() == {"password": "new,old", "user": "u"}

    def test_missing_previous_version_is_not_an_error(self):
        source = secrets_manager.SecretsManagerSource(self.client({"password": "new"}, None), "arn:secret")
        assert source.load().values() == {"password": "new"}

    def test_other_errors_are_wrapped(self):
        client = MagicMock()
        client.get_secret_value.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "GetSecretValue"
        )
        with pytest.raises(RuntimeError, match="could not load otto config properties from secrets manager"):
            secrets_manager.SecretsManagerSource(client, "arn").load()

    def test_secret_without_string_is_empty(self):
        client = MagicMock()
        client.get_secret_value.return_value = {"VersionStages": ["AWSCURRENT"]}
        assert secrets_manager.SecretsManagerSource(client, "arn").load().is_empty()

    def test_on_changed_matches_arn_or_name(self):
        source = secrets_manager.SecretsManagerSource(
            MagicMock(), "arn:aws:secretsmanager:eu:1:secret:db-AbC"
        )
        assert source.on_changed(
            SecretsManagerChangeEvent("aws.secretsmanager", "t", "arn:aws:secretsmanager:eu:1:secret:db-AbC")
        )
        assert source.on_changed(SecretsManagerChangeEvent("aws.secretsmanager", "t", "db"))
        assert not source.on_changed(SecretsManagerChangeEvent("aws.secretsmanager", "t", "other"))
        assert source.has_secrets()

    def test_factory_requires_the_arn(self):
        with pytest.raises(RuntimeError, match="otto.config.aws.secrets.arn"):
            Context(
                "a",
                profile="production",
                configuration=bootstrap(otto__config__sources__enabled="aws.secrets"),
            )

    def test_factory_combines_one_source_per_arn(self):
        client = self.client({"k": "v"}, None)
        registry = ClientRegistry()
        registry.register(secrets_manager.CLIENT_KEY, client)
        ctx = Context(
            "a",
            profile="production",
            client_registry=registry,
            configuration=bootstrap(
                otto__config__sources__enabled="aws.secrets", otto__config__aws__secrets__arn="arn:1, arn:2"
            ),
        )
        assert ConfigurationProvider(ctx).get_value("k") == "v"
        assert {call.kwargs["SecretId"] for call in client.get_secret_value.call_args_list} == {
            "arn:1",
            "arn:2",
        }


class TestS3Toggles:
    @pytest.mark.parametrize(
        ("key", "expected"),
        [
            ("toggles/on.feature_a", ("feature_a", True)),
            ("toggles/off.feature_b", ("feature_b", False)),
            ("toggles/ON.Feature", ("Feature", True)),
            ("on.root", ("root", True)),
            ("toggles/readme.txt", None),
            ("toggles/on.", None),
            ("toggles/", None),
        ],
    )
    def test_parse_toggle_key(self, key, expected):
        assert s3_toggles.parse_toggle_key(key) == expected

    def test_loads_toggles_from_key_names_only(self):
        client = paginated(
            {"Contents": [{"Key": "toggles/on.a"}, {"Key": "toggles/off.b"}]},
            {"Contents": [{"Key": "toggles/off.a"}, {"Key": "toggles/junk"}]},
            {},
        )
        source = s3_toggles.S3TogglesSource(client, "bucket", "toggles")

        assert source.load().values() == {"a": True, "b": False}
        client.get_paginator.return_value.paginate.assert_called_once_with(Bucket="bucket", Prefix="toggles/")

    def test_folder_is_normalised_but_empty_prefix_is_kept(self):
        client = paginated({})
        s3_toggles.S3TogglesSource(client, "b", "")  # no exception, prefix stays ""
        assert s3_toggles._as_s3_folder("") == ""
        assert s3_toggles._as_s3_folder("x/") == "x/"
        assert s3_toggles._as_s3_folder("x") == "x/"

    def test_failure_is_wrapped(self):
        client = MagicMock()
        client.get_paginator.return_value.paginate.side_effect = RuntimeError("denied")
        with pytest.raises(RuntimeError, match="could not load otto config toggles from S3"):
            s3_toggles.S3TogglesSource(client, "b", "t").load()

    def test_factory_requires_bucket_and_folder(self):
        with pytest.raises(RuntimeError, match="otto.config.aws.s3.toggles.bucket.name"):
            Context(
                "a",
                profile="production",
                configuration=bootstrap(otto__config__sources__enabled="aws.s3.toggles"),
            )
        with pytest.raises(RuntimeError, match="otto.config.aws.s3.toggles.folder.name"):
            Context(
                "a",
                profile="production",
                configuration=bootstrap(
                    otto__config__sources__enabled="aws.s3.toggles",
                    otto__config__aws__s3__toggles__bucket__name="b",
                ),
            )
