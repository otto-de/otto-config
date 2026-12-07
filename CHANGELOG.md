# Release Notes

## 0.1.17
* **[python]**: Add a native Python package ([python/](python/), `pip install otto-config`) porting the library to Python 3.11+ with full feature parity with the Go module: all six configuration sources (AWS AppConfig, Secrets Manager, Parameter Store, S3 toggles, Hashicorp Vault, local files), event-driven refresh via SQS/EventBridge, a background-thread refresh scheduler, a REST configuration endpoint with FastAPI and Flask integrations, and dataclass binding (`otto_config.bind`) as the Pythonic equivalent of Java's `@PropertyValue`. Vault, FastAPI and Flask support are optional extras (`otto-config[vault]`, `[fastapi]`, `[flask]`). See the [Python section](README.md#python) of the README for full documentation and usage examples.
* **[ci]**: Add a dedicated `python` job (ruff, mypy, pytest on Python 3.11 and 3.13) to the `build-main.yml` workflow.
* **[python]**: Add runnable Python demos under [demo/python](demo/python): `app_library.py` (direct use without HTTP) and `fastapi_framework.py` / `flask_framework.py` (REST configuration endpoint), which run offline with `OTTO_CONFIG_PROFILE=local`. Honour `AWS_REGION` when creating AWS clients, like the Java and Go AWS SDKs (boto3 itself only reads `AWS_DEFAULT_REGION`).
* **[ci]**: Extend the release workflow with a `python` job that publishes the Python package to PyPI using the `PYPI_API_TOKEN` secret and attaches the distributions to the GitHub release (see [PUBLISHING.md](PUBLISHING.md#python-package)). The package version in `python/pyproject.toml` must match the release version.
* **[go]**: Serve the fixture payload under `GET /config` in the `demo/go/gin-framework` demo, and run that demo in the e2e suite (the previous target, `app-library`, has no HTTP server).
* **[python]**: Include the `LICENSE` in the sdist and wheel and expand the package README shown on PyPI.
* **[ci]**: Add the Python FastAPI demo to the `e2e` suite (`DemoE2ETest`) and CI job, asserting the same fixture `/config` payload as the other demos against the shared docker-compose (moto/vault) stack.
* **[docs]**: Add [AGENTS.md](AGENTS.md) documenting the Java, Go and Python implementations and the rule that features and fixes must be applied to all of them to keep parity.
* **[go]**: Add a native Go module ([go/](go/)) porting the library to Go with full feature parity: all six configuration sources (AWS AppConfig, Secrets Manager, Parameter Store, S3 toggles, Hashicorp Vault, local files), event-driven refresh via SQS/EventBridge, a REST configuration endpoint (plain `net/http` and gin integrations), and struct-tag based property binding (`bind` package) as the idiomatic Go equivalent of Java's `@PropertyValue`. See the [Go section](README.md#go) of the README for full Go documentation and usage examples.
* **[go]**: Add runnable Go examples and demos, all under `go/examples/`: a zero-dependency `quickstart`, a full AWS/Vault-backed `direct` demonstrating direct in-process usage without HTTP/gin, and `plain` / `gin` REST-endpoint demo servers.
* **[ci]**: Add a dedicated `go` job (gofmt, vet, build, test) to the `build-main.yml` workflow, and extend the release workflow to tag the Go module `go/vX.Y.Z` alongside each Java release. Go modules aren't published to Maven Central or GitHub Packages; they're consumed directly via `go get` (see [PUBLISHING.md](PUBLISHING.md#go-module)).
* **[ci]**: Extend the `e2e` test harness (`DemoE2ETest`) to also build and launch the `go/examples/plain` binary against the shared docker-compose (moto/vault) stack, asserting the same fixture `/config` payload as the Spring, Helidon, and plain Java demos.

## 0.1.16
* **[core]**: Support Spring Boot 4. Spring Boot 4 moved `EnvironmentPostProcessor` to `org.springframework.boot` and deprecated the old interface for removal. The new `SpringBoot4EnvironmentPostProcessor` is registered under the new `spring.factories` key, next to the existing one for Spring Boot 3. Spring Boot 4 runs both, so the otto-config property source is only added once. Spring Boot 3 applications are unaffected.
* **[build]**: Compile `SpringBoot4EnvironmentPostProcessor` against Spring Boot 4 in its own source set, packaged into the same jar. A new `springBoot4Test` suite, part of `check`, runs the jar in a Spring Boot 4 application.

## 0.1.15
* **[core]**: Fix a race in `ConfigurationCache.setProperties()`: the cache was emptied (`clear()`) before being refilled (`putAll()`), so concurrent readers could briefly get `null` for keys that exist in the sources, on every refresh. The content is now swapped atomically as an immutable snapshot. `getProperties()` / `getPropertyNames()` now return an unmodifiable snapshot instead of the live map. Fixes [#7](https://github.com/otto-de/otto-config/issues/7).

## 0.1.14
* **[core]**: Add pluggable metrics via the `de.otto.config.core.metrics.ConfigMetrics` SPI. Reports source requests (`hit`/`miss`/`refresh`), source load duration and outcome (`success`/`empty`/`failure`), HTTP calls of built-in REST clients (e.g. Vault: status and latency), full/poll refresh duration, and received change events. Register an implementation via `META-INF/services/de.otto.config.core.metrics.ConfigMetrics` or `ConfigMetricsRegistry.register(...)`.
* **[core]**: Metrics are opt-in: enable with `otto.config.metrics.enabled=true` (default `false`). When disabled or when no implementation is registered, all calls are no-ops. Exceptions thrown by an implementation are caught and logged and never affect configuration loading; providers that fail to load (e.g. missing Micrometer on the classpath) are skipped with a `WARN`.
* **[core]**: Add `MicrometerConfigMetrics` adapter (Micrometer is a `compileOnly` dependency; not auto-registered). Publishes `otto.config.source.requests`, `otto.config.source.loads`, `otto.config.http.requests`, `otto.config.refresh` and `otto.config.change.events` to `Metrics.globalRegistry`, which Spring Boot exposes via Actuator. See [docs/ADVANCED.md](docs/ADVANCED.md#metrics).
* **[demo]**: Add metrics examples: Spring (Micrometer adapter, `/actuator/metrics` and `/actuator/prometheus`), Helidon (bridge into Helidon's built-in `/metrics`), and plain Java (custom counting implementation).

## 0.1.13
* **[core]**: Add logging to the Hashicorp Vault source. Token generation (AppRole and AWS IAM), token renewal, and secret/metadata reads are logged at `DEBUG`; login and fetch failures are logged at `ERROR`. No tokens, credentials, or secret values are logged. Enable via `logging.level.de.otto.config.client.hashicorp=DEBUG` and `logging.level.de.otto.config.source.hashicorp=DEBUG`.
* **[core]**: Improve HTTP error diagnostics. `RestException` messages now include the request method and URL, elapsed time, the response body (whitespace-collapsed, truncated to 512 chars) and identifying response headers (`server`, `via`, `content-type`, `x-request-id`, `x-amzn-requestid`, `x-amzn-trace-id`, `x-amz-cf-id`), e.g. to tell a load-balancer `502` apart from a Vault error. Request headers (including the Vault token) are never included. Vault read failures now log the stack trace once (in `Source`) instead of three times.

## 0.1.12
* **[core]**: Make the refresh scheduling configurable via `otto.config.refresh.interval` (default `PT5M`, full refresh of all sources) and `otto.config.refresh.poll.interval` (default `PT10S`, change-event polling). Both accept ISO-8601 durations and work for Spring and Helidon. See [docs/ADVANCED.md](docs/ADVANCED.md#refresh-scheduling).

## 0.1.11
* **[core]**: Replace `System.out.println` debug output in `SsmSource` with `log.debug`, avoiding noisy stdout logging in production.

## 0.1.10
* **[core]**: Add a REST API (`SpringConfigurationEndpoint` for Spring, `HelidonConfigurationEndpoint` for Helidon) that exposes configuration values over HTTP (`GET /configs`, `GET /configs/{key}`, `GET /{app}/configs`, `GET /{app}/configs/{key}`), enabling non-Java clients to consume centralized configuration. Disabled by default; enable via `otto.config.endpoint.configs.enabled=true` and optionally expose additional apps via `otto.config.endpoint.configs.apps`. See [docs/ADVANCED.md](docs/ADVANCED.md#-rest-api) for details.
* **[core]**: Secret-backed properties (AWS Secrets Manager, Hashicorp Vault, and SSM `SecureString` parameters) are automatically excluded from REST endpoint responses; they remain fully available to in-process Java code as before.
* **[core]**: Support an app-specific SSM path prefix override (`<appName>.otto.config.aws.ssm.path.prefix`), used when exposing other applications' configuration through the REST endpoint.

## 0.1.9
* **[core]**: Fix nondeterministic source ordering in `SourceDiscovery`. Sources are now returned in the order declared in `otto.config.sources.enabled`, matching the user's intent and no longer depending on JVM-specific `Class#getMethods()` ordering.
* **[build]**: Migrate release pipeline to JReleaser targeting the new Maven Central Portal (`central.sonatype.com`).
* **[ci]**: Run the build workflow on pushes to `feat/**`, `fix/**`, and `chore/**` branches.

## 0.1.7
* Previous release (see git history)

## 0.1.6
* Previous release (see git history)

## 0.1.4
* Previous release (see git history)

## 0.1.3
* Previous release (see git history)

## 0.1.1
* Previous release (see git history)

## 0.1.0
* Initial release
