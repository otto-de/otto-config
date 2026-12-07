# otto-config (Python)

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/otto-de/otto-config/blob/main/LICENSE)

Python port of [Otto Config](https://github.com/otto-de/otto-config): dynamic, centralized configuration
management using AWS AppConfig, Secrets Manager, Parameter Store, Hashicorp Vault and local files. Update
feature toggles and application properties across distributed services without redeploying code.

It has feature parity with the Java library and the Go module: the same configuration keys, source ids and
behavior. Requires **Python 3.11+**.

## Install

```bash
pip install otto-config                   # core + AWS sources (boto3)
pip install "otto-config[vault]"          # + Hashicorp Vault source (hvac)
pip install "otto-config[fastapi]"        # + FastAPI integration
pip install "otto-config[flask]"          # + Flask integration
pip install "otto-config[all]"            # everything
```

## Quick start

```python
from otto_config import Cache, ConfigurationProvider, Context, get_value_as_bool

# The bootstrap configuration tells Otto Config which sources to use and how to reach them.
bootstrap = Cache(
    {
        "otto.config.sources.enabled": "aws.appconfig.properties,aws.secrets,aws.ssm",
        "otto.config.aws.secrets.arn": "arn:aws:secretsmanager:eu-central-1:123456789012:secret:my-secret",
    }
)
ctx = Context("my-application", profile="production", configuration=bootstrap)
provider = ConfigurationProvider(ctx)

database_url = provider.get_value_or("database.url", "jdbc:h2:mem:testdb")
search_enabled = get_value_as_bool(provider, "feature.search.enabled", False)
```

Keep values fresh in the background:

```python
from otto_config import scheduler

sched = scheduler.start_default(ctx)  # full refresh every 5 minutes, poll every 10 seconds
```

## Features

- Sources: AWS AppConfig (properties and toggles), Secrets Manager, Parameter Store, S3 toggles,
  Hashicorp Vault and local files
- Event-driven refresh via SQS/EventBridge
- Relaxed key lookup (`feature.search-enabled` = `feature.searchEnabled` = `FEATURE_SEARCH_ENABLED`)
- Dataclass binding (`otto_config.bind`)
- REST configuration endpoint with FastAPI and Flask integrations

## Documentation

Full documentation, configuration reference and demos are in the
[repository README](https://github.com/otto-de/otto-config#python) and its
[`demo/python`](https://github.com/otto-de/otto-config/tree/main/demo/python) directory.
