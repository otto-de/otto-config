import pytest

from otto_config import aws


@pytest.fixture(autouse=True)
def clean_region_env(monkeypatch):
    for name in ("AWS_REGION", "AWS_DEFAULT_REGION", "AWS_CONFIG_FILE", "AWS_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", "/nonexistent")


def test_aws_region_is_honoured_like_in_the_java_and_go_sdks(monkeypatch):
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    assert aws.create_client("sqs").meta.region_name == "eu-central-1"


def test_aws_region_takes_precedence_over_the_boto3_default(monkeypatch):
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    assert aws.create_client("ssm").meta.region_name == "eu-west-1"


def test_boto3_default_region_still_works(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")
    assert aws.create_client("ssm").meta.region_name == "us-west-2"


def test_explicit_session_region_wins(monkeypatch):
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    assert aws.create_session("ap-south-1").region_name == "ap-south-1"
