# Development Guide

This guide provides detailed instructions for setting up your development environment to work on Otto Config.

This repository contains three independent implementations of otto-config: the **Java** library
(root Gradle project + `demo/java`, `demo/spring`, `demo/helidon`), the **Go** module (`go/`,
with its runnable examples in `demo/go`) and the **Python** package (`python/`). This guide covers
Java first; see [Go Development](#go-development) and [Python Development](#python-development)
below for the Go- and Python-specific workflows.

## Prerequisites

- **Java 21** or later
- **Gradle** (wrapper included)
- **Docker** (optional, for local Vault testing)
- **AWS CLI** configured (for AWS integration testing)
- **Git**

## Building the Project

```bash
# Clone the repository
git clone https://github.com/otto-de/otto-config.git
cd otto-config

# Build the project
./gradlew clean build

# Run tests
./gradlew test

# Generate JavaDoc
./gradlew javadoc
```

## Running Locally for Testing

When developing or testing Otto Config locally, you can use file-based configuration sources instead of connecting to AWS or Vault.

### 1. Create Local Configuration Files

Create `src/main/resources/properties.json` in your application or demo project:

```json
{
  "properties": {
    "database.url": "jdbc:h2:mem:testdb",
    "feature.search.enabled": "true",
    "cache.timeout": "3600"
  },
  "toggles": {
    "new_feature": { "enabled": true },
    "beta_ui": { "enabled": false }
  }
}
```

### 2. Set Profile for Local Development

Configure your application to use the local profile:

**Spring Boot:**
```bash
--spring.profiles.active=local
```

**Helidon:**
```bash
-Dmp.config.profile=local
```

**Plain Java:**
```java
System.setProperty("otto.config.profile", "local");
```

**Via Environment Variable:**
```bash
export OTTO_CONFIG_SOURCES_ENABLED=file
```

### 3. Run Your Application

With the local profile set, Otto Config will automatically load configuration from your local `properties.json` file. This allows you to test configuration changes without connecting to external services.

## Running Demo Projects

Otto Config includes three demo projects showcasing integration with different frameworks:

### 1. Plain Java Demo

```bash
cd demo/java
./gradlew run
```

### 2. Spring Boot Demo

```bash
cd demo/spring
./gradlew bootRun --args='--spring.profiles.active=local'
```

### 3. Helidon Demo

```bash
cd demo/helidon
./gradlew run -Pmp.config.profile=local
```

## Important: Refresh Scheduler for Local Testing

When running demos with the **local** profile (file-based configuration), the configuration refresh scheduler is **enabled** by default. This means the application will periodically refresh configuration from AWS AppConfig, Vault, and other sources.

**Note on SSO credentials:** If you pause the debugger or leave the app running for a while, your AWS SSO credentials may expire. When the refresh scheduler runs and credentials have expired, AWS SDK will attempt to refresh them. Ensure your SSO session is active before launching the demos, or the refresh may fail.

If you experience credential expiration issues during debugging:
1. Re-authenticate your AWS SSO session: `aws sso login --profile search-develop-admin`
2. Restart the demo application
3. Alternatively, you can temporarily disable the scheduler by setting `otto.config.scheduler.enabled=false` in the launch configuration environment variables

## Local Development with Vault

For testing Hashicorp Vault integration locally:

### Start Local Vault Server

```bash
# From project root
./demo/ci/start_vault.sh
```

This script:
- Starts Vault in dev mode on `http://localhost:8200`
- Configures AppRole authentication
- Sets up test secrets
- Outputs the `VAULT_ROLE_ID` and `VAULT_SECRET_ID` for use in your application

### Stop Local Vault Server

```bash
./demo/ci/stop_vault.sh
```

## Go Development

The Go module lives entirely in [go/](../go/) with its own `go.mod`; its runnable examples live in
[demo/go](../demo/go) as a separate, unpublished module (with a `replace` directive back to `../go`).
See the [Go section](../README.md#go) of the main README for full Go usage documentation; this
section covers the build/test workflow only.

### Prerequisites

- **Go 1.24+** (the module pins `toolchain go1.24.6` in `go.mod`; the `go` command downloads it
  automatically if your installed version is older)

### Build & Test

```bash
cd go

go build ./...
go vet ./...
gofmt -l .      # should print nothing; run `gofmt -w .` to fix
go test ./...
```

### Running Go Demos

The Go demos load configuration from real AWS AppConfig and Vault, just like the Java examples.

**Using VS Code (Recommended)**

Just use **Run & Debug** (Cmd+Shift+D):
- Select **"Go App Library Demo"** or **"Go Gin Framework Demo"**
- Click the green play button

The launch configuration will:
1. Run the `vault` pre-launch task which:
   - Starts the Vault server via `demo/ci/start_vault.sh`
   - Waits for credentials to be written to `.env` file
2. Load `VAULT_ROLE_ID` and `VAULT_SECRET_ID` from `.env` via the `envFile` setting
3. Set AWS credentials (`AWS_PROFILE=search-develop-admin`, `AWS_REGION=eu-central-1`)
4. Launch the Go debugger with all required environment variables
5. Demo connects to real AWS AppConfig

The `.env` file is created in the project root by the vault startup script and is in `.gitignore` (never committed).

**Command-line Setup**

```bash
# Start Vault server (this creates .env with credentials)
./demo/ci/start_vault.sh

# In another terminal, verify .env was created
cat .env

# Set the environment variables
source .env
export AWS_PROFILE=search-develop-admin
export AWS_REGION=eu-central-1

# Run a demo
cd demo/go
go run ./app-library
go run ./gin-framework
```

## Python Development

The Python package lives entirely in [python/](../python/) (`src/otto_config` for the library,
`tests/` for its tests) and is managed with [uv](https://docs.astral.sh/uv/). See the
[Python section](../README.md#python) of the main README for usage documentation; this section covers
the build/test workflow only.

### Prerequisites

- **Python 3.11+**
- **uv** (`brew install uv` or see the [uv docs](https://docs.astral.sh/uv/getting-started/installation/))

### Build & Test

```bash
cd python

uv sync                          # creates .venv with the library and all dev dependencies
uv run pytest                    # tests (AWS and Vault clients are mocked; no network needed)
uv run ruff check .              # lint
uv run ruff format --check .     # formatting; run `uv run ruff format .` to fix
uv run mypy                      # strict type check of src/
uv build                         # sdist + wheel in dist/
```

To check another interpreter, e.g. the minimum supported version: `uv run --python 3.11 --isolated pytest`.

### Running Python Demos

The demos live in [demo/python](../demo/python) as a separate, unpublished project that depends on the
local `python/` package (editable). Run `uv sync` there once, then:

```bash
cd demo/python

# Offline: reads demo/python/properties.json, no AWS or Vault
OTTO_CONFIG_PROFILE=local uv run python app_library.py
OTTO_CONFIG_PROFILE=local uv run python fastapi_framework.py
OTTO_CONFIG_PROFILE=local uv run python flask_framework.py

# Against AWS and Vault: start Vault first (writes .env), as for the Go demos
cd ../.. && ./demo/ci/start_vault.sh && source .env && cd demo/python
export AWS_REGION=eu-central-1 AWS_PROFILE=search-develop-admin
uv run python app_library.py
```

In VS Code use the **Python …** entries in **Run & Debug**; the configurations to add to your
(git-ignored) `.vscode/launch.json` are in the [README](../README.md#python-demos).

## VS Code Development Setup

### tasks.json

Create `.vscode/tasks.json` to start Vault automatically:

```json
{
    "version": "2.0.0",
    "tasks": [
        {
            "label": "vault",
            "type": "shell",
            "command": "${workspaceFolder}/demo/ci/start_vault.sh",
            "problemMatcher": []
        }
    ]
}
```

### launch.json

Create `.vscode/launch.json` for debugging demo applications:

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "type": "java",
            "name": "Java Demo",
            "request": "launch",
            "mainClass": "de.otto.config.demo.Main",
            "projectName": "java",
            "env": {
                "AWS_REGION": "eu-central-1",
                "AWS_PROFILE": "search-develop-admin"
            },
            "preLaunchTask": "vault"
        },
        {
            "type": "java",
            "name": "Spring Boot Demo",
            "request": "launch",
            "mainClass": "de.otto.config.demo.DemoApplication",
            "projectName": "spring",
            "args": [
                "--spring.profiles.active=local"
            ],
            "env": {
                "AWS_REGION": "eu-central-1",
                "AWS_PROFILE": "search-develop-admin"
            },
            "preLaunchTask": "vault"
        },
        {
            "type": "java",
            "name": "Helidon Demo",
            "request": "launch",
            "mainClass": "io.helidon.microprofile.cdi.Main",
            "projectName": "helidon",
            "vmArgs": "-Dmp.config.profile=local",
            "env": {
                "AWS_REGION": "eu-central-1",
                "AWS_PROFILE": "search-develop-admin"
            },
            "preLaunchTask": "vault"
        },
        {
            "type": "go",
            "name": "Go App Library Demo",
            "request": "launch",
            "mode": "debug",
            "program": "${workspaceFolder}/demo/go/app-library",
            "cwd": "${workspaceFolder}/demo/go/app-library",
            "env": {
                "AWS_REGION": "eu-central-1",
                "AWS_PROFILE": "search-develop-admin"
            },
            "envFile": "${workspaceFolder}/.env",
            "preLaunchTask": "vault"
        },
        {
            "type": "go",
            "name": "Go Gin Framework Demo",
            "request": "launch",
            "mode": "debug",
            "program": "${workspaceFolder}/demo/go/gin-framework",
            "cwd": "${workspaceFolder}/demo/go/gin-framework",
            "env": {
                "AWS_REGION": "eu-central-1",
                "AWS_PROFILE": "search-develop-admin"
            },
            "envFile": "${workspaceFolder}/.env",
            "preLaunchTask": "vault"
        }
    ]
}
```

The launch configurations include:

**Java Demos** (require `preLaunchTask: "vault"`):
- **Java Demo**: Plain Java application
- **Spring Boot Demo**: Spring Boot with local profile
- **Helidon Demo**: MicroProfile/Helidon server

All Java demos load configuration from AWS AppConfig using the `search-develop-admin` AWS profile.

**Go Demos** (debuggable with Go extension):
- **Go App Library Demo**: How to integrate otto-config into your Go service (standard pattern)
- **Go Gin Framework Demo**: Gin framework integration with REST endpoint for serving config

All Go demos load configuration from AWS AppConfig using the `search-develop-admin` AWS profile.

### Environment Variables

Create a `.env` file in the project root (add to `.gitignore`):

```bash
# For local Vault testing (get these values from start_vault.sh output)
VAULT_ROLE_ID=your-role-id-here
VAULT_SECRET_ID=your-secret-id-here

# AWS Configuration (for AWS integration testing)
# AWS_PROFILE=your-profile-name
# AWS_REGION=us-east-1

# Optional: AWS resource ARNs for testing
# OTTO_CONFIG_AWS_SECRETS_ARN=arn:aws:secretsmanager:...
# OTTO_CONFIG_AWS_SSM_PATH_PREFIX=/your/path
```

## Testing with AWS Services

### Local Testing (No AWS Required)

Use the built-in file-based configuration:

1. Create `src/main/resources/properties.json` in your demo project
2. Set profile to `local` or `test`
3. Run the application

```json
{
  "properties": {
    "database.url": "jdbc:h2:mem:testdb",
    "feature.enabled": "true"
  },
  "toggles": {
    "new_feature": { "enabled": true }
  }
}
```

### AWS Integration Testing

To test with real AWS services:

1. Configure AWS credentials:
   ```bash
   aws configure
   ```

2. Deploy test infrastructure:
   ```bash
   cd demo/terraform
   terraform init
   terraform apply
   ```

3. Update your environment variables with the created resource ARNs

4. Run the demo with AWS sources enabled:
   ```bash
   OTTO_CONFIG_SOURCES_ENABLED=aws.appconfig.properties,aws.secrets,aws.ssm ./gradlew bootRun
   ```

## Project Structure

```
otto-config/
├── src/main/java/de/otto/config/
│   ├── core/              # Core interfaces and implementations
│   ├── integration/       # Framework integrations (Spring, Helidon)
│   └── source/           # Configuration source implementations
├── src/test/java/        # Unit and integration tests
├── go/                   # Go module (library only)
├── demo/
│   ├── java/            # Plain Java demo
│   ├── spring/          # Spring Boot demo
│   ├── helidon/         # Helidon demo
│   ├── go/              # Go examples (separate module, replace ../go)
│   └── terraform/       # Test infrastructure
├── docs/                # Documentation
└── gradle/              # Gradle configuration
```

## Running Tests

```bash
# Run all tests
./gradlew test

# Run tests for a specific module
./gradlew :demo:spring:test

# Run with coverage
./gradlew test jacocoTestReport

# Run integration tests (requires AWS credentials)
./gradlew integrationTest
```

## Code Style

The project uses:
- **Lombok** for reducing boilerplate
- **SLF4J** for logging
- **Standard Java naming conventions**

Run the formatter before committing:
```bash
./gradlew spotlessApply
```

## Debugging

### Enable Debug Logging

Add to `application.properties` or `logback.xml`:

```properties
logging.level.de.otto.config=DEBUG
```

For Vault only (token login/renewal and secret reads):

```properties
logging.level.de.otto.config.client.hashicorp=DEBUG
logging.level.de.otto.config.source.hashicorp=DEBUG
```

Login and fetch failures are logged at `ERROR` regardless of the debug level.

### Common Issues

**Issue**: Vault connection failed
- **Solution**: Ensure Vault is running (`./demo/ci/start_vault.sh`)

**Issue**: AWS credentials not found
- **Solution**: Run `aws configure` or set `AWS_PROFILE` environment variable

**Issue**: Tests failing with SourceException
- **Solution**: Check that local profile is active or test resources exist

**Issue**: VS Code - Application properties not loading (resources not found)
- **Root Cause**: VS Code's Java extension uses the `bin/` directory (Eclipse-style) for compiled classes and resources, while Gradle uses `build/`. When debugging from VS Code, the application can't find resources because they're only in `build/resources/` and not in `bin/`.
- **Solution**: The project includes Gradle tasks (`syncResourcesToVSCode` and `syncTestResourcesToVSCode`) that automatically copy resources from `build/resources/` to `bin/` after processing. These run automatically when you build or run `./gradlew processResources`.
- **Manual Trigger**: If resources are stale, run `./gradlew processResources processTestResources`
- **Note**: This issue is specific to VS Code's Java extension and does not occur in IntelliJ IDEA or production environments

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md) for contribution guidelines.

## Questions?

- Open an [issue](https://github.com/otto-de/otto-config/issues)
- Contact the maintainers (see [MAINTAINERS](../MAINTAINERS))
