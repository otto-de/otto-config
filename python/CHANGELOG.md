# Python Package Release Notes

Release notes for the Python package (`otto-config` on PyPI, import name `otto_config`). The package is
versioned and released independently of the Java library (see [CHANGELOG.md](../CHANGELOG.md) for Java)
and the Go module (see [go/CHANGELOG.md](../go/CHANGELOG.md)), via the `Release Python` workflow. Add a
`## <version>` section here before releasing; see [PUBLISHING.md](../PUBLISHING.md#python-package).

## 0.1.17
* Add a native Python package porting the library to Python 3.11+ with full feature parity with the Go module: all six configuration sources (AWS AppConfig, Secrets Manager, Parameter Store, S3 toggles, Hashicorp Vault, local files), event-driven refresh via SQS/EventBridge, a background-thread refresh scheduler, a REST configuration endpoint with FastAPI and Flask integrations, and dataclass binding (`otto_config.bind`) as the Pythonic equivalent of Java's `@PropertyValue`. Vault, FastAPI and Flask support are optional extras (`otto-config[vault]`, `[fastapi]`, `[flask]`). See the [Python section](../README.md#python) of the README for documentation and usage examples.
* Honour `AWS_REGION` when creating AWS clients, like the Java and Go AWS SDKs (boto3 itself only reads `AWS_DEFAULT_REGION`).
* Runnable Python demos live in [demo/python](../demo/python): `app_library.py` (direct use without HTTP) and `fastapi_framework.py` / `flask_framework.py` (REST configuration endpoint). They run offline with `OTTO_CONFIG_PROFILE=local`.
