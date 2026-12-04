import json

import pytest

from conftest import bootstrap
from otto_config import Context, get_value_as_bool
from otto_config.provider import ConfigurationProvider
from otto_config.sources import file
from otto_config.sources.file import FileSource

DOCUMENT = {
    "properties": {"database.url": "jdbc:h2:mem:testdb", "port": 8080},
    "toggles": {"new_feature": {"enabled": True}, "beta_ui": {"enabled": False}},
}


def write(tmp_path, document=DOCUMENT):
    path = tmp_path / "properties.json"
    path.write_text(json.dumps(document))
    return path


def test_loads_properties_section(tmp_path):
    source = FileSource.properties(write(tmp_path))
    assert source.kind == "properties"
    assert source.get_or_load().values() == {"database.url": "jdbc:h2:mem:testdb", "port": "8080"}


def test_loads_toggles_section(tmp_path):
    source = FileSource.toggles(write(tmp_path))
    assert source.kind == "toggles"
    assert source.get_or_load().values() == {"new_feature": True, "beta_ui": False}


def test_missing_file_and_missing_section_are_empty(tmp_path):
    assert FileSource.properties(tmp_path / "absent.json").get_or_load().is_empty()
    assert FileSource.toggles(write(tmp_path, {"properties": {"a": "1"}})).get_or_load().is_empty()


def test_invalid_json_is_logged_and_yields_empty(tmp_path):
    path = tmp_path / "properties.json"
    path.write_text("{not json")
    source = FileSource.properties(path)
    assert source.get_or_load().is_empty()
    with pytest.raises(ValueError):
        source.load()


def test_fallback_requires_local_profile_and_existing_file(tmp_path):
    path = write(tmp_path)
    assert file.should_fallback(Context("a", profile="local"), path)
    assert file.should_fallback(Context("a"), path)
    assert not file.should_fallback(Context("a", profile="production"), path)
    assert not file.should_fallback(Context("a", profile="local"), tmp_path / "absent.json")


def test_aws_source_ids_fall_back_to_the_local_file_in_local_profiles(tmp_path, monkeypatch):
    write(tmp_path)
    monkeypatch.chdir(tmp_path)

    ctx = Context(
        "app",
        profile="local",
        configuration=bootstrap(
            otto__config__sources__enabled="aws.appconfig.properties,aws.appconfig.toggles,aws.s3.toggles,"
            "aws.secrets,aws.ssm,hashicorp.vault"
        ),
    )

    provider = ConfigurationProvider(ctx)
    assert provider.get_value("database.url") == "jdbc:h2:mem:testdb"
    assert get_value_as_bool(provider, "new_feature", False) is True
    assert get_value_as_bool(provider, "beta_ui", True) is False
    assert len(ctx.source_registry.values()) == 6
