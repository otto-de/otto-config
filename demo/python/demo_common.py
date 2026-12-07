"""Shared setup for the otto-config Python demos."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from otto_config import Cache, ConfigurationProvider, Context, get_value_as_bool
from otto_config.bind import config_field

SERVICE_NAME = "otto-config"


def env_or(key: str, default: str) -> str:
    return os.environ.get(key) or default


@dataclass
class DemoConfig:
    """Populated straight from otto-config by ``register``.

    The Python equivalent of Java's ``@PropertyValue``-annotated fields and Go's ``config`` tags.
    """

    my_key1: str = config_field("myKey1", default="<missing>")
    my_key2: str = config_field("myKey2", default="<missing>")
    logging_enabled: bool = config_field("logging.enabled", default=False)


def create_context(*, notifications: bool, endpoint: bool) -> Context:
    """Create a context pointing at the demo/local stack (moto + Vault + AppConfig stub).

    Same sources and keys as the Java and Go demos. Vault AppRole credentials come from the
    ``VAULT_ROLE_ID`` / ``VAULT_SECRET_ID`` environment variables (written to ``.env`` by
    ``demo/ci/start_vault.sh``). With ``OTTO_CONFIG_PROFILE=local`` every AWS and Vault source reads
    ``properties.json`` from the working directory instead, so the demos also run fully offline.
    """
    seed = {
        "otto.config.sources.enabled": "aws.appconfig.properties,aws.appconfig.toggles,aws.s3.toggles,"
        "aws.secrets,aws.ssm,hashicorp.vault",
        "otto.config.aws.secrets.arn": "otto-config",
        "otto.config.aws.s3.toggles.bucket.name": "otto-config-feature-toggles",
        "otto.config.aws.s3.toggles.folder.name": "feature-toggles/",
        "otto.config.aws.ssm.path.prefix": "/search/develop/otto-config",
        "otto.config.hashicorp.vault.url": "http://localhost:8200",
        "otto.config.hashicorp.vault.path": "cftsearch/data/service/otto-config/develop/auth",
        "otto.config.hashicorp.vault.prev.versions": "3",
        "otto.config.hashicorp.vault.auth.type": "approle",
        "otto.config.hashicorp.vault.auth.approle.role.id": env_or("VAULT_ROLE_ID", ""),
        "otto.config.hashicorp.vault.auth.approle.secret.id": env_or("VAULT_SECRET_ID", ""),
        "otto.config.aws.change.notifications.enabled": str(notifications).lower(),
    }
    if notifications:
        seed["otto.config.aws.change.notifications.queue.url"] = (
            "http://localhost:5000/123456789012/otto-config-config-changes"
        )
    if endpoint:
        seed["otto.config.endpoint.configs.enabled"] = "true"
        seed["otto.config.endpoint.configs.apps"] = SERVICE_NAME

    return Context(
        SERVICE_NAME,
        profile=env_or("OTTO_CONFIG_PROFILE", "default"),
        configuration=Cache(seed),
    )


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def config_payload(provider: ConfigurationProvider) -> dict[str, object]:
    """The fixture values every demo serves under ``GET /config`` (asserted by the e2e tests)."""
    return {
        "myKey1": provider.get_value("myKey1"),
        "myKey2": provider.get_value("myKey2"),
        "logging.enabled": provider.get_value("logging.enabled"),
        "logging_enabled": get_value_as_bool(provider, "logging_enabled", False),
        "s3_toggle1": get_value_as_bool(provider, "s3_toggle1", False),
        "s3_toggle2": get_value_as_bool(provider, "s3_toggle2", False),
        "some_secret": provider.get_value("some_secret"),
        "some_ssm_value": provider.get_value("some_ssm_value"),
    }
