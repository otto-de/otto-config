# Publishing otto-config

otto-config is released via [JReleaser](https://jreleaser.org/), which uploads to:

- **Maven Central** (via the new Central Portal: `https://central.sonatype.com`)
- **GitHub Packages** (`https://maven.pkg.github.com/otto-de/otto-config`)

The release also creates a Git tag and a GitHub Release automatically.

This document covers the Java library. The Go module and the Python package are released separately, each
with its own workflow and version — see [Go Module](#go-module) and [Python Package](#python-package).

## Release Process (Recommended)

### 1. Prepare the release

Update the version in [build.gradle](build.gradle) — remove the `-SNAPSHOT` suffix:

```gradle
def otto_config_version = "0.2.0"  // was "0.2.0-SNAPSHOT"
```

Add an entry to [CHANGELOG.md](CHANGELOG.md) describing what's changed:

```markdown
## 0.2.0
* New feature X
* Bugfix Y
```

Commit and push:

```bash
git add build.gradle CHANGELOG.md
git commit -m "chore: prepare release 0.2.0"
git push
```

### 2. Trigger the Release workflow

```bash
gh workflow run release-java.yml -f version=0.2.0
```

Or via the GitHub UI: **Actions → Release Java → Run workflow**, and enter the version.

The [`.github/workflows/release-java.yml`](.github/workflows/release-java.yml) workflow will:

1. Validate that the input `version` matches `otto_config_version` in `build.gradle`
2. Build release notes from the matching `## <version>` section of `CHANGELOG.md`
3. Run `./gradlew jreleaserConfig` to validate the JReleaser configuration
4. Run `./gradlew check` (all tests)
5. Run `./gradlew publish` — stages artifacts (jar, sources, javadoc, pom) to `build/staging-deploy`
6. Run `./gradlew jreleaserFullRelease` — signs artifacts, creates the git tag (`v0.2.0`),
   creates the GitHub Release, and uploads to GitHub Packages + Maven Central Portal

### 3. Bump to next SNAPSHOT

After a successful release, update `build.gradle` to the next development version:

```gradle
def otto_config_version = "0.3.0-SNAPSHOT"
```

Commit and push.

## Credentials

All publishing credentials are configured as **organizational secrets** in the `otto-de` GitHub org
and are automatically available to the release workflow:

| Secret                   | Purpose                                    |
| ------------------------ | ------------------------------------------ |
| `GITHUB_TOKEN`           | Auto-provided by Actions; publishes to GitHub Packages & creates releases |
| `GPG_SECRET_KEY`         | ASCII-armored GPG private key used to sign artifacts |
| `GPG_PUBLIC_KEY`         | ASCII-armored GPG public key |
| `GPG_PASSPHRASE`         | Passphrase for the GPG key |
| `MAVENCENTRAL_USERNAME`  | User token username from https://central.sonatype.com |
| `MAVENCENTRAL_PASSWORD`  | User token password from https://central.sonatype.com |

## Version Rules

- ⚠️ Release versions must be `X.Y.Z` — no `-SNAPSHOT` suffix
- ⚠️ Git tags use a `v` prefix (`v0.2.0`); artifacts do not (`otto-config-0.2.0.jar`) — JReleaser handles this
- ⚠️ Never put `v` in `build.gradle`
- ⚠️ Maven Central releases are **immutable** — a released version cannot be overwritten.
  If a release is bad, bump to the next patch (`0.2.1`) and re-release.

## Local Testing

### Publish to local Maven repo

```bash
./gradlew publishToMavenLocal
ls ~/.m2/repository/de/otto/config/otto-config/$(grep otto_config_version build.gradle | grep -o '"[^"]*"' | tr -d '"')/
```

You should see the jar, sources jar, javadoc jar, pom, and Gradle module file.

### Publish to the staging directory

```bash
./gradlew clean publish
ls build/staging-deploy/de/otto/config/otto-config/<version>/
```

This mirrors what CI does before handing off to JReleaser.

### Validate the JReleaser config

Requires the JReleaser env vars listed above (they can be dummy values for a syntax check):

```bash
JRELEASER_GITHUB_TOKEN=dummy \
JRELEASER_GPG_SECRET_KEY=dummy \
JRELEASER_GPG_PUBLIC_KEY=dummy \
JRELEASER_GPG_PASSPHRASE=dummy \
JRELEASER_MAVENCENTRAL_USERNAME=dummy \
JRELEASER_MAVENCENTRAL_PASSWORD=dummy \
./gradlew jreleaserConfig
```

## Retrying a Failed Release

If `jreleaserFullRelease` failed **before** the git tag was created — just fix the issue and re-run.

If the git tag was created but publishing failed:

```bash
# Delete the tag locally and remotely
git tag -d v0.2.0
git push --delete origin v0.2.0
# Delete the GitHub Release from the Releases page if it was created
# Fix the issue, then re-run the workflow
```

If artifacts were published to Maven Central: you cannot overwrite them. Bump the patch version and release again.

The failed run's `build/jreleaser/trace.log` is uploaded as a workflow artifact for debugging.

## Go Module

The Go module in [go/](go/) has its **own release process and version number**, independent of the Java
library. A Java release never touches Go tags, and a Go release never touches Java artifacts, so
changing only Java (or only Go) code doesn't force a release of the other.

Go modules aren't published to Maven Central or GitHub Packages; neither concept exists for Go.
Instead, a Go module is "published" simply by pushing a semver git tag, which consumers then fetch
directly from GitHub via `go get` (transparently mirrored and checksummed by `proxy.golang.org` /
`sum.golang.org` — no credentials or manual upload step needed).

Because the Go module lives in the `go/` subdirectory rather than the repository root, Go's
multi-module-repo convention (see [go.dev/ref/mod#vcs-version](https://go.dev/ref/mod#vcs-version))
requires its version tags to be prefixed with the subdirectory path: `go/vX.Y.Z`, rather than the bare
`vX.Y.Z` tags used for the Java release.

### 1. Prepare the release

Add a `## <version>` section to [go/CHANGELOG.md](go/CHANGELOG.md), then commit and push to `main`:

```bash
git add go/CHANGELOG.md
git commit -m "chore(go): prepare Go release 0.2.0"
git push
```

There is no version file to bump — the version is the tag.

### 2. Trigger the Release Go workflow

```bash
gh workflow run release-go.yml -f version=0.2.0
```

Or via the GitHub UI: **Actions → Release Go → Run workflow**.

The [`.github/workflows/release-go.yml`](.github/workflows/release-go.yml) workflow will:

1. Validate that `version` is `X.Y.Z` and that the tag `go/vX.Y.Z` doesn't already exist
2. Build release notes from the matching `## <version>` section of `go/CHANGELOG.md`, plus the commits
   that touched `go/` since the previous `go/v*` tag
3. Run `gofmt`, `go vet`, `go build` and `go test` in `go/`
4. Create and push the annotated tag `go/vX.Y.Z`
5. Create a GitHub Release for that tag (not marked as "latest", so the Java release stays the latest)

After a release, consumers can immediately run:

```bash
go get github.com/otto-de/otto-config/go@v0.2.0
```

(It may take a few minutes for a brand-new tag to be indexed by `proxy.golang.org`; `go get` falls
back to fetching directly from GitHub in the meantime.)

### Retrying a failed Go release

Go module versions are immutable once fetched through `proxy.golang.org`. If the workflow failed
**before** the "Tag Go module" step, just fix the issue and re-run. If the tag was pushed but a later step
failed, create the GitHub Release manually (`gh release create go/vX.Y.Z --latest=false ...`). If the tag
itself is bad, don't delete and re-push it — release the next patch version.

## Python Package

The Python package in [python/](python/) has its **own release process and version number**, independent of
the Java library and the Go module. A Java or Go release never touches PyPI or Python tags, and a Python
release never touches Java artifacts or Go tags.

The package is published to [PyPI](https://pypi.org/project/otto-config/) as `otto-config`. Like the Go
module, it lives in a subdirectory, so its git tags are prefixed: `python/vX.Y.Z`.

### 1. Prepare the release

Set `version` in [python/pyproject.toml](python/pyproject.toml) to the release version without the
`.dev0` suffix (e.g. `0.2.0`, not `0.2.0.dev0`), refresh the lock file, and add a `## <version>` section to
[python/CHANGELOG.md](python/CHANGELOG.md). Then commit and push to `main`:

```bash
(cd python && uv lock) && (cd demo/python && uv lock)   # the demo's lock file records the package version
git add python/pyproject.toml python/uv.lock demo/python/uv.lock python/CHANGELOG.md
git commit -m "chore(python): prepare Python release 0.2.0"
git push
```

### 2. Trigger the Release Python workflow

```bash
gh workflow run release-python.yml -f version=0.2.0
```

Or via the GitHub UI: **Actions → Release Python → Run workflow**.

The [`.github/workflows/release-python.yml`](.github/workflows/release-python.yml) workflow will:

1. Validate that `version` is `X.Y.Z`, that the tag `python/vX.Y.Z` doesn't already exist, and that it
   matches `version` in `python/pyproject.toml`
2. Build release notes from the matching `## <version>` section of `python/CHANGELOG.md`, plus the commits
   that touched `python/` since the previous `python/v*` tag
3. Run `ruff check`, `ruff format --check`, `mypy` and `pytest` (on Python 3.13 and on the minimum, 3.11),
   then build the sdist and wheel
4. Publish them to PyPI using the `PYPI_API_TOKEN` secret
5. Create and push the annotated tag `python/vX.Y.Z`
6. Create a GitHub Release for that tag with the distributions attached (not marked as "latest", so the
   Java release stays the latest)

### 3. Bump to the next development version

After a successful release, set `version` in `python/pyproject.toml` to the next development version
(e.g. `0.3.0.dev0`), run `uv lock` in `python/` and `demo/python/`, and commit.

### One-time PyPI setup (API token)

The workflow authenticates to PyPI with an API token stored as the `PYPI_API_TOKEN` secret.

1. Create a PyPI account at <https://pypi.org/account/register/> and enable 2FA (required).
2. Create a token at <https://pypi.org/manage/account/token/>. The first time, the project `otto-config`
   does not exist yet, so choose scope **Entire account**.
3. Store it as the `PYPI_API_TOKEN` secret (value starting with `pypi-`) in the `otto-de/otto-config`
   repository (*Settings → Secrets and variables → Actions*) or as an organization secret.
4. After the first successful release, create a new token scoped to the `otto-config` project only,
   replace the secret with it, and delete the account-wide token.

Prefer a token owned by a shared or team PyPI account, and add a second owner to the project, so
publishing does not depend on one person.

### Retrying a failed Python release

PyPI versions are **immutable**: a published version cannot be overwritten, even after deleting it. If the
workflow failed **before** the "Publish to PyPI" step (validation, lint, tests, build), just fix the issue and
re-run. If the package was published but a later step failed, do not re-run the workflow (it would fail on
the existing PyPI version); instead create the tag and release manually:

```bash
git tag -a python/v0.2.0 -m "Python package release 0.2.0" <commit> && git push origin python/v0.2.0
gh release create python/v0.2.0 python/dist/* --latest=false --title "Python package 0.2.0" --notes-file <notes>
```

If the published release itself is bad, release the next patch version.

### Local testing

```bash
cd python
uv build                                  # builds dist/*.tar.gz and dist/*.whl
uv run --with twine twine check dist/*    # optional metadata check
```

## Consuming the Published Artifact

### From Maven Central

```gradle
repositories { mavenCentral() }
dependencies { implementation 'de.otto.config:otto-config:0.2.0' }
```

### From GitHub Packages

```gradle
repositories {
    maven {
        url = uri("https://maven.pkg.github.com/otto-de/otto-config")
        credentials {
            username = project.findProperty("gpr.user") ?: System.getenv("GITHUB_ACTOR")
            password = project.findProperty("gpr.token") ?: System.getenv("GITHUB_TOKEN")
        }
    }
}
dependencies { implementation 'de.otto.config:otto-config:0.2.0' }
```

### From `go get` (Go module)

```bash
go get github.com/otto-de/otto-config/go@v0.2.0
```

```go
import ottoconfig "github.com/otto-de/otto-config/go"
```

### From PyPI (Python package)

```bash
pip install otto-config==0.2.0
```

```python
from otto_config import Context, ConfigurationProvider
```

## References

- [JReleaser documentation](https://jreleaser.org/guide/latest/)
- [Maven Central Portal](https://central.sonatype.com/)
- [Go modules reference](https://go.dev/ref/mod) — versioning rules for modules in repository subdirectories
- [edison-microservice release setup](https://github.com/otto-de/edison-microservice) — the reference implementation this project follows
