"""Creation of boto3 sessions and clients with the same environment handling as the Java and Go SDKs."""

from __future__ import annotations

import os
from typing import Any

import boto3


def region_from_environment() -> str | None:
    """The region from ``AWS_REGION``, which the Java and Go AWS SDKs honour but boto3 does not.

    boto3 only reads ``AWS_DEFAULT_REGION``; honouring ``AWS_REGION`` as well lets a deployment
    configure all three implementations the same way. ``AWS_REGION`` takes precedence, as in the
    Java SDK. When unset, boto3's own resolution applies (``AWS_DEFAULT_REGION``, shared config).
    """
    return os.environ.get("AWS_REGION") or None


def create_session(region_name: str | None = None) -> boto3.Session:
    return boto3.Session(region_name=region_name or region_from_environment())


def create_client(service_name: str, **kwargs: Any) -> Any:
    """Create a boto3 client for ``service_name``, honouring ``AWS_REGION`` (see above)."""
    return create_session().client(service_name, **kwargs)  # type: ignore[call-overload]
