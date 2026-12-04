"""AWS S3 toggles source (``aws.s3.toggles``).

Reads feature toggle state purely from object key names (``on.<name>`` / ``off.<name>`` under a
configured prefix) without ever reading object content, so it only requires ``s3:ListBucket``.
Mirrors Java's ``S3TogglesSource``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from botocore.config import Config

from otto_config.aws import create_client
from otto_config.configuration import get_value_as_string
from otto_config.domain import TOGGLES_KIND, Toggles
from otto_config.source import RawConfig, Source, register_source_factory
from otto_config.sources import file

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

    from otto_config.context import Context

CLIENT_KEY = "s3"
BUCKET_NAME_KEY = "otto.config.aws.s3.toggles.bucket.name"
FOLDER_NAME_KEY = "otto.config.aws.s3.toggles.folder.name"

_ON_PREFIX = "on."
_OFF_PREFIX = "off."


def _as_s3_folder(location: str) -> str:
    # Ends with "/" so that it only matches its own prefix, not e.g. "<folder>-archive/".
    return location if not location or location.endswith("/") else location + "/"


def parse_toggle_key(key: str) -> tuple[str, bool] | None:
    """Interpret an object key's file name as a toggle: ``on.<name>`` / ``off.<name>``.

    The prefix is matched case-insensitively. Returns ``(name, enabled)``, or ``None`` if the key
    does not follow this convention.
    """
    file_name = key.rsplit("/", 1)[-1]
    lowered = file_name.lower()

    if lowered.startswith(_ON_PREFIX):
        name, enabled = file_name[len(_ON_PREFIX) :], True
    elif lowered.startswith(_OFF_PREFIX):
        name, enabled = file_name[len(_OFF_PREFIX) :], False
    else:
        return None
    return (name, enabled) if name else None


class S3TogglesSource(Source):
    """Loads :class:`~otto_config.domain.Toggles` from S3 object key names under a bucket prefix."""

    def __init__(self, client: S3Client, bucket_name: str, toggles_folder: str) -> None:
        super().__init__()
        self._client = client
        self._bucket_name = bucket_name
        self._toggles_folder = _as_s3_folder(toggles_folder)

    @property
    def kind(self) -> str:
        return TOGGLES_KIND

    def empty(self) -> RawConfig:
        return Toggles.empty()

    def load(self) -> RawConfig:
        toggles: dict[str, bool] = {}
        try:
            paginator = self._client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self._bucket_name, Prefix=self._toggles_folder):
                for obj in page.get("Contents", []):
                    parsed = parse_toggle_key(obj["Key"])
                    if parsed is None:
                        continue
                    name, enabled = parsed
                    toggles[name] = toggles.get(name, False) or enabled
        except Exception as e:
            raise RuntimeError(f"could not load otto config toggles from S3: {e}") from e
        return Toggles(toggles)


def _require(ctx: Context, key: str) -> str:
    value = get_value_as_string(ctx.configuration, key)
    if not value:
        raise ValueError(f"missing required configuration key: {key}")
    return value


def _create_source(ctx: Context) -> Source:
    if file.should_fallback(ctx):
        return file.FileSource.toggles()

    bucket_name = _require(ctx, BUCKET_NAME_KEY)
    toggles_folder = _require(ctx, FOLDER_NAME_KEY)

    # Force path-style addressing (endpoint/bucket/key instead of bucket.endpoint/key).
    # Virtual-hosted style needs the bucket subdomain to be DNS-resolvable, which real AWS
    # endpoints are but local S3-compatible stacks (moto, LocalStack) generally are not; that
    # fails as a slow DNS lookup rather than a clean connection error. Path-style is fully
    # supported by AWS S3 for this source's ListObjectsV2 use case.
    client = ctx.client_registry.register_if_absent(
        CLIENT_KEY, lambda: create_client("s3", config=Config(s3={"addressing_style": "path"}))
    )
    return S3TogglesSource(client, bucket_name, toggles_folder)


register_source_factory("aws.s3.toggles", _create_source)
