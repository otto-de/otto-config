# Contributing to Otto Config

Thank you for your interest in contributing to Otto Config! We welcome contributions from the community.

## How to Contribute

### Reporting Issues

If you find a bug or have a feature request:

1. Check the [existing issues](https://github.com/otto-de/otto-config/issues) to avoid duplicates
2. Create a new issue with a clear title and description
3. Include steps to reproduce (for bugs) or use cases (for features)
4. Add relevant labels if possible

### Submitting Changes

1. **Fork the repository** and create your branch from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes**:
   - Follow the existing code style
   - Add tests for new functionality
   - Update documentation as needed
   - Ensure all tests pass: `./gradlew clean test`

3. **Commit your changes**:
   - Write clear, descriptive commit messages
   - Reference relevant issue numbers (e.g., "Fixes #123")

4. **Push to your fork** and submit a pull request:
   ```bash
   git push origin feature/your-feature-name
   ```

5. **Respond to feedback** during the review process

### Code Style

This repository contains parallel **Java, Go and Python** implementations that are kept at feature
parity: a feature or fix in one belongs in all three. See [AGENTS.md](AGENTS.md) for the rules and the
per-language build/test commands.

- Use **Java 21** language features appropriately
- Follow standard Java naming conventions
- Use Lombok annotations where appropriate
- Keep methods focused and testable
- Add JavaDoc for public APIs

### Testing

- Write unit tests for new functionality
- Ensure integration tests pass
- Aim for good test coverage
- Test with multiple configuration sources

#### End-to-end tests

The `:e2e` subproject exercises all three demo apps (Spring, Helidon, plain Java) against
the real `demo/local/` docker-compose stack (moto + vault + appconfigdata-stub). Each demo
exposes a `GET /config` endpoint; the test asserts on the seeded fixture values.

E2E tests are opt-in — they're excluded from `./gradlew check` (they need Docker and are slow).
Run them locally with:

```
./gradlew :e2e:test -PrunE2E
```

### Documentation

- Update the README for user-facing changes
- Add JavaDoc for public APIs
- Update relevant files in `docs/` for advanced topics
- Include code examples where helpful
- **Add an entry to [CHANGELOG.md](CHANGELOG.md) under the next `## <version>` heading for any user-facing change** — the release workflow requires it

## Release Process

Java releases are automated via GitHub Actions using [JReleaser](https://jreleaser.org/). The workflow publishes to Maven Central and GitHub Packages, creates the git tag, and drafts the GitHub Release.

**Quick steps:**

1. Update `otto_config_version` in `build.gradle` (drop the `-SNAPSHOT` suffix)
2. Add a `## <version>` section in `CHANGELOG.md` describing the changes
3. Commit and push
4. Trigger the workflow: `gh workflow run release-java.yml -f version=<version>` (or via the Actions UI)
5. After success, bump `build.gradle` back to the next `X.Y.Z-SNAPSHOT`

The Go module in `go/` and the Python package in `python/` are released separately and independently, each with its own version and changelog:
- Go: add a `## <version>` section to `go/CHANGELOG.md` and run `gh workflow run release-go.yml -f version=<version>`.
- Python: set `version` in `python/pyproject.toml` (no `.dev0`), add a `## <version>` section to `python/CHANGELOG.md` and run `gh workflow run release-python.yml -f version=<version>`.

See **[PUBLISHING.md](PUBLISHING.md)** for full details, credential requirements, and how to retry failed releases.

## Development Setup

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for detailed development environment setup instructions.

## Questions?

If you have questions about contributing, feel free to:
- Open an issue for discussion
- Reach out to the maintainers (see [MAINTAINERS](MAINTAINERS))

## License

By contributing, you agree that your contributions will be licensed under the Apache License 2.0.
