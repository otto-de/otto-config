# AGENTS.md

Guidance for AI coding agents (and humans) working in this repository.

## One library, three implementations

Otto Config exists as three **independent implementations of the same library**. They are intended to
stay at **feature parity**: same concepts, same configuration keys, same behavior, idiomatic code in each
language.

| Implementation | Location | Language / tooling | Tests | Examples |
|---|---|---|---|---|
| **Java** (reference) | repo root (`src/`, `build.gradle`) | Java 21, Gradle | `src/test`, `src/springBoot4Test`, `e2e/` | `demo/java`, `demo/spring`, `demo/helidon` |
| **Go** | [`go/`](go/) | Go 1.24+, own `go.mod` | `*_test.go` next to the code | `demo/go` |
| **Python** | [`python/`](python/) | Python 3.11+, uv + hatchling | `python/tests/` | `demo/python` |

Java is the reference implementation: the Go and Python packages are faithful ports of it, and their
doc comments reference the Java class they mirror (e.g. "Mirrors Java's `ProviderEndpoint`").

## The parity rule

> **A feature, behavior change or bug fix in one implementation must be applied to the other two in the
> same change, unless it is language-specific.**

When asked to add or change something in any one implementation:

1. **Implement it in all three** (Java, Go, Python), following each language's idioms (see the concept map
   below). Do not stop after the first one and do not leave "port later" TODOs.
2. **Keep externally visible behavior identical**: configuration keys (`otto.config.*`), source ids
   (`aws.ssm`, `hashicorp.vault`, ...), defaults, parsing rules, key normalization, error handling
   (e.g. load errors are logged and the last-known-good value is kept), and REST endpoint routes and
   responses.
3. **Add tests in all three**, covering the same cases. Mirror the existing test layout of each
   implementation; do not copy test code verbatim across languages.
4. **Update the docs once per implementation where they differ**: the matching section of
   [README.md](README.md) (Java sections, `## Go`, `## Python`), [docs/](docs/), and the demos under `demo/`
   if the feature is user-facing.
5. **Add a changelog entry per affected implementation**, each under that implementation's in-development
   version: [CHANGELOG.md](CHANGELOG.md) for Java, [go/CHANGELOG.md](go/CHANGELOG.md) for Go and
   [python/CHANGELOG.md](python/CHANGELOG.md) for Python. Describe the same change in each (idiomatically
   worded). Pure build/CI changes use `**[ci]**` / `**[build]**` in the root [CHANGELOG.md](CHANGELOG.md).
6. **Run each implementation's checks** (below) before finishing.

If the change genuinely cannot or should not apply to every implementation (framework integrations such as
Spring/Helidon/gin/FastAPI/Flask, build tooling, language-specific idioms like Go struct tags or Python
dataclasses), say so explicitly in the change description and in the CHANGELOG entry. If an implementation
has drifted from the others, bring it back in line or flag it; do not widen the gap.

When working on a request that names only one language, still check the other two for the same
feature or bug and either port it or tell the user what you left out and why.

## Concept map

| Concept | Java | Go (`go/`) | Python (`python/src/otto_config/`) |
|---|---|---|---|
| Entry point | `ConfigurationProvider` | `NewConfigurationProvider` | `ConfigurationProvider` |
| Context | `Context` | `Context` (`NewContext`, options) | `Context` (keyword args) |
| Bootstrap config / cache | `ConfigurationCache` | `Cache[T]` | `Cache` (`configuration.py`, `cache.py`) |
| Relaxed key lookup | `PropertyNameNormalizer` | `GenerateVariants` | `normalizer.generate_variants` |
| Source base (caching, last-known-good) | `Source<T>` | `Source`, `CachedSource` | `Source` |
| Source discovery | `@SourceCreator` + ServiceLoader | `RegisterSourceFactory` in `init()` (blank import) | `register_source_factory` (built-ins imported lazily by id) |
| Raw data | `Properties`, `Toggles` | `domain` package | `domain` package |
| Sources | `AppConfigSource`, `SecretsManagerSource`, `SsmSource`, `S3TogglesSource`, `VaultSource`, `FileSource` | `source/{appconfig,secretsmanager,ssm,s3toggles,vault,file}` | `sources/{appconfig,secrets_manager,ssm,s3_toggles,vault,file}.py` |
| Combined per-ARN/path source | `CombinedPropertySource` | `NewCombinedPropertiesSource` | `CombinedPropertiesSource` |
| Event-driven refresh (SQS/EventBridge) | `AwsChangeEventListener` | `event` package | `events.py`, `listeners.py` |
| Refresh scheduling | Spring/Helidon `RefreshScheduler` | `scheduler` package | `scheduler.py` |
| Refreshable values | `RefreshableProperty`, `RefreshablePropertyVersion` | `property.go`, `propertyversion.go` | `property.py` |
| Binding onto objects | `@PropertyValue` | `bind` package (struct tags) | `bind.py` (`config_field` dataclasses) |
| REST endpoint | `ProviderEndpoint` + Spring/Helidon | `endpoint` package, `integration/gin` | `endpoint.py`, `integrations/{fastapi,flask}.py` |
| Shared clients | `ClientRegistry` | `ClientRegistry` | `ClientRegistry` (string keys, `CLIENT_KEY` per source) |

Use the Java class named in the table as the specification when porting, and the existing Go/Python
counterparts as the model for idioms.

## Build, test and lint

Run the checks for every implementation you touched (which should be all three, per the parity rule).

```bash
# Java (repo root)
./gradlew clean check

# Go
cd go && gofmt -l . && go vet ./... && go build ./... && go test ./...
# (gofmt -l must print nothing; also check demo/go if you changed an example)

# Python
cd python && uv sync && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

The e2e suite (`./gradlew :e2e:test -PrunE2E`) needs Docker and runs the demos against `demo/local/`; run it
when changing source or endpoint behavior if Docker is available.

CI mirrors these commands: `.github/workflows/build-main.yml` has the `build`, `go`, `python` and `e2e` jobs.

## Conventions

- **Independent versions and releases.** Each implementation has its own version, changelog and release
  workflow: Java `build.gradle` (`X.Y.Z-SNAPSHOT`, tag `vX.Y.Z`, `release-java.yml`), Go (tag `go/vX.Y.Z`,
  `release-go.yml`) and Python `python/pyproject.toml` (`X.Y.Z.dev0`, tag `python/vX.Y.Z`,
  `release-python.yml`). A release of one never touches the others, so their numbers may differ. See
  [PUBLISHING.md](PUBLISHING.md); never change release versions as part of a feature.
- **Idiomatic, not literal.** Port behavior, not syntax: Go uses generics, interfaces and `init()` registration;
  Python uses protocols, dataclasses and keyword arguments; Java keeps its annotations and SPI. Do not
  introduce one language's patterns into another.
- **Documented deviations.** Where an implementation intentionally differs from Java (e.g. Go's
  `GetValueAsInt` returns the default instead of throwing), keep that stated in a doc comment.
- **Comments:** only where the code needs clarification; reference the Java class a port mirrors.
- **No secrets** in code, tests, demos or docs. Demo credentials come from `.env` (git-ignored).
- **Keep demos working.** If you change public API or configuration, update the demos for all three languages.

## Where things are documented

- [README.md](README.md): usage per language (Java, `## Go`, `## Python`)
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md): local development and per-language build/test workflow
- [docs/AWS_SETUP.md](docs/AWS_SETUP.md): AWS infrastructure and IAM (identical for all implementations)
- [docs/ADVANCED.md](docs/ADVANCED.md): architecture, custom sources and providers
- [PUBLISHING.md](PUBLISHING.md): releases (Maven Central and GitHub Packages, Go tag, PyPI), one workflow each
- [CONTRIBUTING.md](CONTRIBUTING.md): contribution process
