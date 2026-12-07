# Otto Config

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Java Version](https://img.shields.io/badge/Java-21+-orange.svg)](https://openjdk.java.net/)
[![Go Version](https://img.shields.io/badge/Go-1.24+-00ADD8.svg)](https://go.dev/)
[![Python Version](https://img.shields.io/badge/Python-3.11+-3776AB.svg)](https://www.python.org/)
![OSS Lifecycle](https://img.shields.io/osslifecycle?file_url=https%3A%2F%2Fgithub.com%2Fotto-de%2Fotto-config%2Fblob%2Fmain%2FOSSMETADATA)

A library for dynamic, centralized configuration management using AWS AppConfig, Secrets Manager, Parameter Store, and Hashicorp Vault. Otto Config lets you update feature toggles and application properties across distributed services without redeploying code. Available for **Java**, **Go** and **Python**.

## Table of Contents
- [Features](#features)
- [Quick Start](#quick-start)
- [Framework Integration](#framework-integration)
- [Go](#go)
- [Python](#python)- [Configuration Sources](#configuration-sources)
- [Metrics](#metrics)
- [Documentation](#documentation)
- [Contributing](#contributing)

## Features

- **Fast Setup** — Add the dependency and start using configuration immediately
- **Auto Refresh** — Configuration updates every 5 minutes by default (configurable via `otto.config.refresh.interval`, see [Advanced Topics](docs/ADVANCED.md#refresh-scheduling)), no restarts required; optional event-driven refresh available for immediate updates (see [AWS Setup Guide](docs/AWS_SETUP.md#event-driven-refresh))
- **Unified API** — Access properties and toggles from multiple sources through one interface
- **Framework Integration** — Auto-registers with Spring Boot and Helidon; works with plain Java and Clojure too
- **REST API:** Exposes a REST API for accessing configuration values, enabling non-Java apps (such as frontend applications) to consume centralized configuration without direct Otto Config integration
- **Multiple Sources** — AWS AppConfig, Secrets Manager, Parameter Store, Hashicorp Vault, and local files
- **Type Safe** — Built-in support for String, Boolean, and Integer types
- **Pluggable Metrics** — Observe source loads, HTTP calls, and refresh cycles via a pluggable `ConfigMetrics` hook, with a ready-to-use Micrometer adapter (see [Advanced Topics](docs/ADVANCED.md#metrics))

## Quick Start

### 1. Add Dependency

**Gradle:**
```groovy
dependencies {
    implementation "de.otto.config:otto-config:0.1.11"
}
```

**Maven:**
```xml
<dependency>
    <groupId>de.otto.config</groupId>
    <artifactId>otto-config</artifactId>
    <version>0.1.11</version>
</dependency>
```

### 2. Configure Sources

Configure which configuration sources to use via `application.properties` or environment variables. Otto Config supports AWS AppConfig, Secrets Manager, Parameter Store, Hashicorp Vault, and local files.

```properties
# Example: Enable AWS sources for production
otto.config.sources.enabled=aws.appconfig.properties,aws.appconfig.toggles,aws.secrets,aws.ssm
```

See the [Configuration Sources](#configuration-sources) section below for detailed configuration options and the **[AWS Setup Guide](docs/AWS_SETUP.md)** for infrastructure setup including IAM permissions and Terraform examples.

### 3. Use Configuration in Your Code

That's it! Otto Config will automatically discover and integrate with your framework. Access your configuration through standard framework mechanisms or the ConfigurationProvider API.

**For local development and testing**, see the **[Development Guide](docs/DEVELOPMENT.md)** for instructions on running with local configuration files.

## Framework Integration

Otto Config integrates automatically through Java's ServiceLoader (SPI) mechanism. Just add the dependency and it works.

### Spring Boot

Properties are available via standard Spring mechanisms:

```java
@Value("${database.url}")
private String databaseUrl;

@Value("${feature.search.enabled}")
private boolean searchEnabled;

// For auto-refreshing properties
@PropertyValue("feature.search.enabled")
private Property<Boolean> searchEnabledProperty;
```

### Helidon

Use MicroProfile Config:

```java
@Inject
@ConfigProperty(name = "database.url")
private String databaseUrl;

@Inject
@ConfigProperty(name = "feature.search.enabled")
private Boolean searchEnabled;

// For auto-refreshing properties
@Inject
@PropertyValue("feature.search.enabled")
private Property<Boolean> searchEnabledProperty;
```

### Plain Java

Use the ConfigurationProvider directly:

```java
import de.otto.config.core.Context;
import de.otto.config.provider.ConfigurationProvider;
import de.otto.config.source.CoreSourceFactory;

public class MyApplication {
    private final ConfigurationProvider configurationProvider;
    
    public MyApplication() {
        Context context = Context.from("my-application");
        
        this.configurationProvider = ConfigurationProvider.builder()
            .context(context)
            .source(CoreSourceFactory.createPropertiesSource(context))
            .source(CoreSourceFactory.createTogglesSource(context))
            .build();
    }
    
    public void processRequest() {
        String databaseUrl = configurationProvider.getValue("database.url", "jdbc:h2:mem:testdb");
        boolean searchEnabled = configurationProvider.getValueAsBoolean("feature.search.enabled", false);
        
        // Use configuration...
    }
}
```

### Clojure

Use Java interop to access Otto Config:

**Add dependency (deps.edn):**
```clojure
{:deps {de.otto.config/otto-config {:mvn/version "0.1.11"}}}
```

**Or with Leiningen (project.clj):**
```clojure
:dependencies [[de.otto.config/otto-config "0.1.11"]]
```

**Usage:**
```clojure
(ns myapp.config
  (:import [de.otto.config.core Context]
           [de.otto.config.provider ConfigurationProvider]
           [de.otto.config.source CoreSourceFactory]))

(defn create-config-provider []
  (let [context (Context/from "my-application")]
    (-> (ConfigurationProvider/builder)
        (.context context)
        (.source (CoreSourceFactory/createPropertiesSource context))
        (.source (CoreSourceFactory/createTogglesSource context))
        (.build))))

(def config-provider (create-config-provider))

;; Get configuration values
(defn get-database-url []
  (.getValue config-provider "database.url" "jdbc:h2:mem:testdb"))

(defn search-enabled? []
  (.getValueAsBoolean config-provider "feature.search.enabled" false))
```

## Go

Otto Config is also available as a native Go module at [`go/`](go/), with full feature parity: the
same six configuration sources, event-driven refresh, and a REST endpoint -- plus idiomatic Go
additions like struct-tag binding.

> The module lives in the `go/` subdirectory of this repository, so its releases are tagged
> `go/vX.Y.Z` rather than a bare `vX.Y.Z`, and are versioned independently of the Java library
> (see [PUBLISHING.md](PUBLISHING.md#go-module)).

### Add the dependency

```bash
go get github.com/otto-de/otto-config/go@v0.1.11
```

### Read configuration directly (no HTTP/gin required)

```go
import (
	ottoconfig "github.com/otto-de/otto-config/go"
	_ "github.com/otto-de/otto-config/go/source/appconfig"
	_ "github.com/otto-de/otto-config/go/source/secretsmanager"
	_ "github.com/otto-de/otto-config/go/source/ssm"
)

func main() {
	ctx, err := ottoconfig.NewContext("my-application")
	if err != nil {
		log.Fatal(err)
	}

	provider := ottoconfig.NewConfigurationProvider(ctx)

	databaseURL := provider.GetValueOr("database.url", "jdbc:h2:mem:testdb")
	searchEnabled := ottoconfig.GetValueAsBool[string](provider, "feature.search.enabled", false)

	// Use configuration...
}
```

Sources are enabled via the same `otto.config.sources.enabled` convention as Java, either through
environment variables (`OTTO_CONFIG_SOURCES_ENABLED=aws.appconfig.properties,aws.secrets,aws.ssm`) or a
local `properties.json` file for development.

### Bind values onto a struct

```go
type AppConfig struct {
	DatabaseURL   string `config:"database.url,default=jdbc:h2:mem:testdb"`
	SearchEnabled bool   `config:"feature.search.enabled,default=false"`
}

var cfg AppConfig
if _, err := bind.Register(ctx, "app-config", &cfg); err != nil {
	log.Fatal(err)
}
// cfg fields are re-populated automatically on every refresh.
```

### Keep configuration fresh in the background

```go
import "github.com/otto-de/otto-config/go/scheduler"

sched := scheduler.StartDefault(ctx) // full refresh every 5m, poll every 10s
defer sched.Stop()
```

### REST endpoint (plain net/http or gin)

```go
handler, err := endpoint.NewHandler(ctx)
if err != nil {
	log.Fatal(err)
}
http.Handle("/", handler.Mux()) // GET /configs, /configs/{key}, /{app}/configs, /{app}/configs/{key}
```

```go
router := gin.Default()
ginconfig.RegisterRoutes(router, ctx)
```

Secret-backed properties (Secrets Manager, Vault, SSM `SecureString`) are always excluded from
endpoint responses, the same as in Java.

### Go package layout

| Source | Package |
|--------|---------|
| **AWS AppConfig** | [`go/source/appconfig`](go/source/appconfig) |
| **AWS Secrets Manager** | [`go/source/secretsmanager`](go/source/secretsmanager) |
| **AWS Parameter Store (SSM)** | [`go/source/ssm`](go/source/ssm) |
| **Hashicorp Vault** | [`go/source/vault`](go/source/vault) |
| **AWS S3 (Toggles)** | [`go/source/s3toggles`](go/source/s3toggles) |
| **Local Files** | [`go/source/file`](go/source/file) |

Blank-import the packages for the sources you want auto-registered
(`_ "github.com/otto-de/otto-config/go/source/appconfig"`), then list them in
`otto.config.sources.enabled` as usual. Infrastructure requirements (IAM permissions, Terraform)
are identical to Java -- see the [AWS Setup Guide](docs/AWS_SETUP.md).

For the Go build/test workflow (running `go build`, `go vet`, `gofmt`, `go test`), see
[Go Development](docs/DEVELOPMENT.md#go-development) in the Development Guide.

See **[demo/go](demo/go)** for complete, runnable programs: a zero-dependency
`quickstart`, a full AWS/Vault-backed `direct` example, and the `plain` net/http and `gin`
REST-endpoint demo servers.

## Python

Otto Config is also available as a Python package at [`python/`](python/) (`otto-config`, import name
`otto_config`), with full feature parity: the same six configuration sources, event-driven refresh, a
REST endpoint for FastAPI and Flask, and dataclass binding as the Pythonic counterpart of Java's
`@PropertyValue`. It requires **Python 3.11+** and uses blocking I/O (boto3) with a background-thread
scheduler.

### Install

```bash
pip install otto-config                   # core + AWS sources (boto3)
pip install "otto-config[vault]"          # + Hashicorp Vault source (hvac)
pip install "otto-config[fastapi]"        # + FastAPI integration
pip install "otto-config[flask]"          # + Flask integration
pip install "otto-config[all]"            # everything
```

### Read configuration directly

```python
from otto_config import Cache, ConfigurationProvider, Context, get_value_as_bool

# The bootstrap configuration tells Otto Config which sources to use and how to reach them.
bootstrap = Cache({
    "otto.config.sources.enabled": "aws.appconfig.properties,aws.secrets,aws.ssm",
    "otto.config.aws.secrets.arn": "arn:aws:secretsmanager:eu-central-1:123456789012:secret:my-secret",
})
ctx = Context("my-application", profile="production", configuration=bootstrap)
provider = ConfigurationProvider(ctx)

database_url = provider.get_value_or("database.url", "jdbc:h2:mem:testdb")
search_enabled = get_value_as_bool(provider, "feature.search.enabled", False)
```

Sources are enabled through the same `otto.config.sources.enabled` convention as Java and Go. Built-in
sources are imported on demand, so there is nothing to register (and `hvac` is only needed if
`hashicorp.vault` is enabled). With a `local`, `test` or `integration-test` profile (or none), the AWS
and Vault sources read `properties.json` from the working directory instead, if it exists.

### Bind values onto a dataclass

```python
from dataclasses import dataclass
from otto_config.bind import config_field, register

@dataclass
class AppConfig:
    database_url: str = config_field("database.url", default="jdbc:h2:mem:testdb")
    search_enabled: bool = config_field("feature.search.enabled", default=False)
    hosts: list[str] = config_field("hosts", default_factory=list)  # comma-separated

cfg = AppConfig()
register(ctx, "app-config", cfg)
# cfg is re-populated automatically on every refresh.
```

Supported field types are `str`, `bool`, `int`, `float` and `list[str]` (optionally `| None`); nested
dataclasses are bound recursively. Values that cannot be converted fall back to the field default.

### Keep configuration fresh in the background

```python
from otto_config import scheduler

sched = scheduler.start_default(ctx)  # full refresh every 5m, poll every 10s (None if disabled)
...
if sched:
    sched.stop()
```

### REST endpoint (FastAPI or Flask)

```python
from fastapi import FastAPI
from otto_config.integrations.fastapi import create_router

app = FastAPI()
app.include_router(create_router(ctx))  # GET /configs, /configs/{key}, /{app}/configs, /{app}/configs/{key}
```

```python
from flask import Flask
from otto_config.integrations.flask import create_blueprint

app = Flask(__name__)
app.register_blueprint(create_blueprint(ctx))
```

Both are thin wrappers around the framework-independent `otto_config.endpoint.EndpointHandler`. Secret-backed
properties (Secrets Manager, Vault, SSM `SecureString`) are always excluded from endpoint responses, the
same as in Java and Go.

### Python module layout

| Source | Module | `otto.config.sources.enabled` id |
|--------|--------|----------------------------------|
| **AWS AppConfig** | [`otto_config.sources.appconfig`](python/src/otto_config/sources/appconfig.py) | `aws.appconfig.properties`, `aws.appconfig.toggles` |
| **AWS Secrets Manager** | [`otto_config.sources.secrets_manager`](python/src/otto_config/sources/secrets_manager.py) | `aws.secrets` |
| **AWS Parameter Store (SSM)** | [`otto_config.sources.ssm`](python/src/otto_config/sources/ssm.py) | `aws.ssm` |
| **Hashicorp Vault** | [`otto_config.sources.vault`](python/src/otto_config/sources/vault.py) | `hashicorp.vault` |
| **AWS S3 (Toggles)** | [`otto_config.sources.s3_toggles`](python/src/otto_config/sources/s3_toggles.py) | `aws.s3.toggles` |
| **Local Files** | [`otto_config.sources.file`](python/src/otto_config/sources/file.py) | (used as fallback and directly) |

Custom sources subclass `otto_config.Source` and are plugged in with `register_source_factory(id, factory)`.
A pre-configured client (e.g. with a custom endpoint, or a stub in tests) can be supplied by registering it
under the source module's `CLIENT_KEY` in a `ClientRegistry` passed to `Context(client_registry=...)`.
Infrastructure requirements (IAM permissions, Terraform) are identical to Java -- see the
[AWS Setup Guide](docs/AWS_SETUP.md).

For the Python build/test workflow (uv, pytest, ruff, mypy), see
[Python Development](docs/DEVELOPMENT.md#python-development) in the Development Guide.

### Python demos

[demo/python](demo/python) contains runnable programs: `app_library.py` (direct use in a long-running
app, no HTTP), `fastapi_framework.py` and `flask_framework.py` (REST configuration endpoint). Like the Go
demos they load configuration from AWS and Vault; with `OTTO_CONFIG_PROFILE=local` they read
[`demo/python/properties.json`](demo/python/properties.json) instead and need neither.

```bash
cd demo/python && uv sync

# Offline, no AWS or Vault required
OTTO_CONFIG_PROFILE=local uv run python fastapi_framework.py     # then: curl localhost:8080/configs

# Against AWS and the local Vault (from the repository root: starts Vault and writes .env)
./demo/ci/start_vault.sh && source .env
export AWS_REGION=eu-central-1 AWS_PROFILE=search-develop-admin
cd demo/python && uv run python app_library.py
```

Note that boto3 itself only reads `AWS_DEFAULT_REGION`; Otto Config additionally honours `AWS_REGION`
(which takes precedence), like the Java and Go AWS SDKs.

**VS Code.** `.vscode/` is git-ignored, so add these configurations to your own `.vscode/launch.json` (they
need the *Python Debugger* extension) and the two tasks below to `.vscode/tasks.json`, next to the existing
`vault` task, then pick them in **Run & Debug**:

```json
{
    "type": "debugpy",
    "name": "Python App Library Demo",
    "request": "launch",
    "program": "${workspaceFolder}/demo/python/app_library.py",
    "cwd": "${workspaceFolder}/demo/python",
    "python": "${workspaceFolder}/demo/python/.venv/bin/python",
    "console": "integratedTerminal",
    "env": { "AWS_REGION": "eu-central-1", "AWS_PROFILE": "search-develop-admin" },
    "envFile": "${workspaceFolder}/.env",
    "preLaunchTask": "python-demo-setup"
},
{
    "type": "debugpy",
    "name": "Python FastAPI Framework Demo",
    "request": "launch",
    "program": "${workspaceFolder}/demo/python/fastapi_framework.py",
    "cwd": "${workspaceFolder}/demo/python",
    "python": "${workspaceFolder}/demo/python/.venv/bin/python",
    "console": "integratedTerminal",
    "env": { "AWS_REGION": "eu-central-1", "AWS_PROFILE": "search-develop-admin" },
    "envFile": "${workspaceFolder}/.env",
    "preLaunchTask": "python-demo-setup"
},
{
    "type": "debugpy",
    "name": "Python Flask Framework Demo",
    "request": "launch",
    "program": "${workspaceFolder}/demo/python/flask_framework.py",
    "cwd": "${workspaceFolder}/demo/python",
    "python": "${workspaceFolder}/demo/python/.venv/bin/python",
    "console": "integratedTerminal",
    "env": { "AWS_REGION": "eu-central-1", "AWS_PROFILE": "search-develop-admin" },
    "envFile": "${workspaceFolder}/.env",
    "preLaunchTask": "python-demo-setup"
},
{
    "type": "debugpy",
    "name": "Python FastAPI Framework Demo (offline)",
    "request": "launch",
    "program": "${workspaceFolder}/demo/python/fastapi_framework.py",
    "cwd": "${workspaceFolder}/demo/python",
    "python": "${workspaceFolder}/demo/python/.venv/bin/python",
    "console": "integratedTerminal",
    "env": { "AWS_REGION": "eu-central-1", "OTTO_CONFIG_PROFILE": "local" },
    "preLaunchTask": "uv-sync-demo-python"
}
```

```json
{
    "label": "uv-sync-demo-python",
    "type": "shell",
    "command": "uv",
    "args": ["sync"],
    "options": { "cwd": "${workspaceFolder}/demo/python" },
    "problemMatcher": []
},
{
    "label": "python-demo-setup",
    "dependsOn": ["vault", "uv-sync-demo-python"],
    "dependsOrder": "sequence",
    "problemMatcher": []
}
```

## Configuration Sources

Otto Config supports multiple configuration sources that can be used together or independently.

### Supported Sources

| Source | Properties | Toggles | Use Case |
|--------|:----------:|:-------:|----------|
| **AWS AppConfig** | ✅ | ✅ | Validated configs with deployment controls |
| **AWS Secrets Manager** | ✅ | ❌ | Encrypted secrets (passwords, API keys) |
| **AWS Parameter Store** | ✅ | ❌ | Hierarchical application settings |
| **Hashicorp Vault** | ✅ | ❌ | Enterprise secret management |
| **AWS S3 (Toggles)** | ❌ | ✅ | Feature toggles as S3 objects (no service code) |
| **Local Files** | ✅ | ✅ | Development & testing |

### Enable Sources

Configure which sources to use in `application.properties`:

```properties
# For local development (default)
otto.config.sources.enabled=file

# For production with AWS
otto.config.sources.enabled=aws.appconfig.properties,aws.appconfig.toggles,aws.secrets,aws.ssm

# With Hashicorp Vault
otto.config.sources.enabled=aws.appconfig.properties,hashicorp.vault
```

### AWS Configuration Quick Reference

**AWS AppConfig**

Automatically configured via Terraform module. see see **[docs/AWS_SETUP.md](docs/AWS_SETUP.md)** for more details.

**AWS Secrets Manager:**

Specify one or more secret ARNs in your application properties:

```properties
otto.config.aws.secrets.arn=arn:aws:secretsmanager:region:account:secret:your-secret-name
```

**AWS Parameter Store:**

Specify one or more path prefixes:

```properties
otto.config.aws.ssm.path.prefix=/your/app/config
```

**Hashicorp Vault:**

Configure the Vault URL, application path, and authentication credentials:

```properties
otto.config.hashicorp.vault.url=https://vault.example.com:8200
otto.config.hashicorp.vault.path=/secret/your-app
otto.config.hashicorp.vault.auth.approle.role.id=${VAULT_ROLE_ID}
otto.config.hashicorp.vault.auth.approle.secret.id=${VAULT_SECRET_ID}
```

**AWS S3 (Feature Toggles):**

Specify the bucket and folder that hold the toggle objects:

```properties
otto.config.sources.enabled=aws.s3.toggles
otto.config.aws.s3.toggles.bucket.name=my-service-bucket
otto.config.aws.s3.toggles.folder.name=feature-toggles/
```

For detailed AWS setup instructions, IAM permissions, and Terraform examples, see **[docs/AWS_SETUP.md](docs/AWS_SETUP.md)**.

## Metrics

Otto Config can report metrics (source cache hits/misses, load durations, HTTP calls, refresh cycles, change events) through a pluggable `ConfigMetrics` SPI. Metrics are **disabled by default (opt-in)** — enable with `otto.config.metrics.enabled=true`. Nothing is collected unless both enabled and an implementation is registered — and if nothing is wired up (or Micrometer isn't on the classpath), it's a silent no-op, never an error.

**Custom implementation** (any app, e.g. plain Java):
```java
public class MyConfigMetrics implements ConfigMetrics {
    @Override
    public void sourceRequested(String source, CacheResult result) {
        // e.g. increment your own counter
    }
}
```
Register it either via `META-INF/services/de.otto.config.core.metrics.ConfigMetrics` (containing the fully-qualified class name) or programmatically:
```java
ConfigMetricsRegistry.register(new MyConfigMetrics());
```
```properties
otto.config.metrics.enabled=true
```

**Spring Boot with Micrometer** — add Micrometer/Actuator, register the bundled adapter, and enable metrics:
```groovy
implementation "org.springframework.boot:spring-boot-starter-actuator"
implementation "io.micrometer:micrometer-registry-prometheus" // or any other Micrometer registry
```
```
# META-INF/services/de.otto.config.core.metrics.ConfigMetrics
de.otto.config.integration.micrometer.MicrometerConfigMetrics
```
```properties
otto.config.metrics.enabled=true
management.endpoints.web.exposure.include=health,metrics,prometheus
```
Query it via `GET /actuator/metrics/otto.config.source.requests` (or scrape `/actuator/prometheus`).

See **[docs/ADVANCED.md#metrics](docs/ADVANCED.md#metrics)** for the full event reference, metric/tag table, and thread-safety notes, and the **[demo/java](demo/java)**, **[demo/spring](demo/spring)**, and **[demo/helidon](demo/helidon)** projects for complete, runnable examples.

## Documentation

- **[AWS Setup Guide](docs/AWS_SETUP.md)** — Detailed AWS configuration for AppConfig, Secrets Manager, Parameter Store, and Vault
- **[Advanced Topics](docs/ADVANCED.md)** — Architecture diagrams, custom sources, custom providers, priority order
- **[Development Guide](docs/DEVELOPMENT.md)** — Local development setup, VS Code configuration, testing (Java, [Go](docs/DEVELOPMENT.md#go-development) and [Python](docs/DEVELOPMENT.md#python-development))
- **[Contributing](CONTRIBUTING.md)** — How to contribute to the project
- **[Publishing](PUBLISHING.md)** — Release and publishing process (JReleaser → Maven Central + GitHub Packages for Java; separate release workflows for the Go module and the PyPI package)
- **[Changelog](CHANGELOG.md)** — Release notes per version

## Examples

Complete working examples are available in the `demo/` directory:
- **[demo/java](demo/java)** — Plain Java application
- **[demo/spring](demo/spring)** — Spring Boot application
- **[demo/helidon](demo/helidon)** — Helidon application
- **[demo/go/quickstart](demo/go/quickstart)** — Simplest possible Go usage: a local embedded file, no AWS/network
- **[demo/go/direct](demo/go/direct)** — Reading config directly in a long-running Go app, no HTTP/gin
- **[demo/go/plain](demo/go/plain)** — Plain Go `net/http` demo server
- **[demo/go/gin](demo/go/gin)** — Gin demo server with the REST configuration endpoint
- **[demo/python](demo/python)** — Python demos: direct library use (`app_library.py`) and REST-endpoint servers for FastAPI and Flask; runs offline with `OTTO_CONFIG_PROFILE=local`

Run examples locally (from the repo root — the Gradle wrapper only exists there):
```bash
# Plain Java
./gradlew :demo:java:run

# Spring Boot
./gradlew :demo:spring:bootRun --args='--spring.profiles.active=local'

# Helidon
./gradlew :demo:helidon:run -Pmp.config.profile=local
```

To exercise the AWS/Vault code paths without hitting real AWS or the
corporate Vault, use the local docker-compose stack (moto + Vault +
AppConfigData stub) documented in **[demo/local/README.md](demo/local/README.md)**:

```bash
cd demo/local && docker compose up -d
until [ -f .env ]; do sleep 1; done
source ./.env && cd ../..
./gradlew :demo:spring:bootRun --args='--spring.profiles.active=moto'
```

To instead run the Go examples against a **real** AWS account (no code
changes needed — the AWS sources use the standard SDK credential chain), see
[Testing the Go Examples Against Real AWS](docs/AWS_SETUP.md#testing-the-go-examples-against-real-aws).

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Reporting Issues

Found a bug or have a feature request? [Open an issue](https://github.com/otto-de/otto-config/issues).

### Development

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for detailed development setup instructions.

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## Maintainers

- Joseph Soliday (joseph.soliday@otto.de)
- Pavlo Fedyna (pavlo.fedyna@otto.de)

## Support

- **Documentation**: See the [docs/](docs/) directory
- **Issues**: [GitHub Issues](https://github.com/otto-de/otto-config/issues)
- **Questions**: Open a discussion or contact the maintainers
