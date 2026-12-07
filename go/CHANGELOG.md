# Go Module Release Notes

Release notes for the Go module (`github.com/otto-de/otto-config/go`). The Go module is versioned and
released independently of the Java library (see [CHANGELOG.md](../CHANGELOG.md) for Java), via the
`Release Go` workflow. Add a `## <version>` section here before releasing; see
[PUBLISHING.md](../PUBLISHING.md#go-module).

## 0.1.17
* Add a native Go module porting the library to Go with full feature parity: all six configuration sources (AWS AppConfig, Secrets Manager, Parameter Store, S3 toggles, Hashicorp Vault, local files), event-driven refresh via SQS/EventBridge, a REST configuration endpoint (plain `net/http` and gin integrations), and struct-tag based property binding (`bind` package) as the idiomatic Go equivalent of Java's `@PropertyValue`. See the [Go section](../README.md#go) of the README for documentation and usage examples.
* Runnable Go demos live in [demo/go](../demo/go).
* The `demo/go/gin-framework` demo serves the fixture payload under `GET /config` and runs in the e2e suite (the previous e2e target, `app-library`, has no HTTP server).
