# Advanced Topics

This document covers advanced customization and architecture details for Otto Config.

## Table of Contents
- [Architecture](#architecture)
- [Priority Order](#priority-order)
- [Refresh Scheduling](#refresh-scheduling)
- [Metrics](#metrics)
- [REST API](#-rest-api)
- [Adding Custom Sources](#adding-custom-sources)
- [Implementing a Custom Provider](#implementing-a-custom-provider)

## Architecture

### High-Level Overview

```mermaid
flowchart TD
  A[📱 <b>Your App</b>] --> B[⚙️ <b>Otto Config</b>]
  B --> C[☁️ <b>AWS AppConfig</b>]
  B --> D[🔐 <b>AWS Secrets Manager</b>] 
  B --> E[📝 <b>AWS Parameter Store</b>]
  B --> F[📝 <b>Hashicorp Vault</b>]
  B --> G[📄 <b>Local Files</b>]

  classDef appStyle fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#000
  classDef ottoConfigStyle fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
  classDef awsStyle fill:#ffebee,stroke:#d32f2f,stroke-width:2px,color:#000

  class A appStyle
  class B ottoConfigStyle
  class C,D,E,F,G awsStyle
```

### Detailed Component Diagram

```mermaid
flowchart TD

    %% Applications
    subgraph A[📱 Applications]
        A1[🌱 <b>Spring Boot App</b>] -->
        A2[☀️ <b>Helidon App</b>]
    end

    %% Framework Integration
    subgraph B[🔗 Framework Integration]
        B1[<b>SpringPropertySource</b><br/><small>Integrates Otto Config with Spring's config system</small>] --> 
        B2[<b>SpringSchedulerConfiguration</b><br/><small>Triggers periodic config refresh in Spring</small>]  -->
        B3[**SpringConfigurationEndpoint**<br/><small>Exposes a REST API in Spring to access configuration values</small>] -->  
        B4[<b>HelidonPropertySource</b><br/><small>Integrates Otto Config with Helidon's config system</small>] --> 
        B5[<b>HelidonSchedulerConfiguration</b><br/><small>Triggers periodic config refresh in Helidon</small>] --> 
        B6[**HelidonConfigurationEndpoint**<br/><small>Exposes a REST API in Helidon to access configuration values</small>]
    end

    %% Core Components
    subgraph C[⚙️ Core Components & Services]
        direction TB
        C1[<b>ConfigurationProvider</b><br/><small>Configuration provider for properties with caching</small>]
        C3[<b>Context</b><br/><small>Framework-agnostic configuration</small>]
        C4[<b>ConfigurationCache</b><br/><small>Cache for all combined and normalized values</small>]
        C5[<b>SourceAggregator</b><br/><small>Combines and normalizes source data</small>]
        C6[<b>ClientRegistry</b><br/><small>Registry for re-usable clients</small>]
        C7[<b>SourceRegistry</b><br/><small>Registry for sources</small>]
        C8[<b>ProviderRegistry</b><br/><small>Registry for providers</small>]
    end

    %% Sources
    subgraph D[📡 Sources]
        D1[<b>AppConfigSource</b><br/><small>AWS AppConfig</small>] --> D2[<b>SecretsManagerSource</b><br/><small>AWS Secrets Manager</small>]  --> D3[<b>SsmSource</b><br/><small>AWS Parameter Store</small>] --> D4[<b>VaultSource</b><br/><small>Hashicorp Vault</small>] --> D5[<b>FileSource</b><br/><small>Local JSON properties.json file</small>]
    end

    %% Internal connections (simplified)
    A -.-> B
    B -.-> C
    C -.-> D

    C1 -.-> C3
    C1 -.-> C4
    C1 -.-> C5

    C3 -.-> C6
    C3 -.-> C7
    C3 -.-> C8

    %% Styling
    classDef subgraphStyle fill:#f9f9f9,stroke:#333,stroke-width:2px,color:#000
    classDef appStyle fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#000
    classDef frameworkStyle fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px,color:#000
    classDef coreStyle fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
    classDef sourceStyle fill:#fce4ec,stroke:#c2185b,stroke-width:2px,color:#000
    classDef externalStyle fill:#ffebee,stroke:#d32f2f,stroke-width:2px,color:#000

    class A1,A2 appStyle
    class B1,B2,B3,B4,B5,B6 frameworkStyle
    class C1,C3,C4,C5,C6,C7,C8,C8 coreStyle
    class D1,D2,D3,D4,D5 sourceStyle

    %% Style invisible links
    linkStyle 0 stroke:transparent,stroke-width:0px
    linkStyle 1 stroke:transparent,stroke-width:0px
    linkStyle 2 stroke:transparent,stroke-width:0px
    linkStyle 3 stroke:transparent,stroke-width:0px
    linkStyle 4 stroke:transparent,stroke-width:0px
    linkStyle 5 stroke:transparent,stroke-width:0px
    linkStyle 6 stroke:transparent,stroke-width:0px
```

### Sequence Diagram

```mermaid
flowchart LR
    A[👤 <b>User Request:</b><br/>configurationProvider.getValue] --> B[🔧 <b>ConfigurationProvider</b><br/>delegates to ConfigurationCache]
    B --> C[📊 <b>ConfigurationCache</b><br/>looks up cached values]
    C --> I[✅ <b>Return cached value</b>]
    
    D[🚀 <b>Service Startup</b>] --> E[📋 <b>ConfigurationProvider</b><br/>loads from sources]
    E --> F[🏭 <b>SourceRegistry</b><br/>Load from AWS/Local]
    F --> G[⚙️ <b>SourceAggregator</b><br/>combine + normalize]
    G --> H[💾 <b>Cache values in</b><br/>ConfigurationCache]
    
    J[⏰ <b>Every 5 minutes</b><br/>Auto refresh] -.-> K[🔄 <b>ConfigurationProvider</b><br/>refresh method]
    K -.-> F
    F -.-> G
    
    H -.-> C
    
    style A fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#000
    style B fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
    style C fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px,color:#000
    style D fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#000
    style E fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
    style F fill:#fff8e1,stroke:#f57c00,stroke-width:2px,color:#000
    style G fill:#ffebee,stroke:#d32f2f,stroke-width:2px,color:#000
    style H fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px,color:#000
    style I fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
    style J fill:#e1f5fe,stroke:#0277bd,stroke-width:2px,color:#000
    style K fill:#e8f5e8,stroke:#388e3c,stroke-width:2px,color:#000
```

## Priority Order

Configuration properties are resolved in this order (highest to lowest priority):
1. **System properties** and environment variables
2. **Otto Config sources** (AWS AppConfig, Secrets Manager, Parameter Store)
3. **Local application config** (application.properties, application.yml)  

This enables local overrides via environment variables for development and testing while maintaining production configurations.

## Refresh Scheduling

Otto Config periodically reloads all configured sources (AWS AppConfig, Secrets Manager, Parameter Store, Vault, …) and polls for change events. Both intervals are configurable and accept [ISO-8601 durations](https://docs.oracle.com/javase/8/docs/api/java/time/Duration.html#parse-java.lang.CharSequence-) (e.g. `PT30S`, `PT2M`, `PT1H`):

| Property | Default | Description |
|---|---|---|
| `otto.config.refresh.enabled` | `true` | Enables/disables the scheduler entirely |
| `otto.config.refresh.interval` | `PT5M` | Interval of the full refresh, which re-reads every source |
| `otto.config.refresh.poll.interval` | `PT10S` | Interval of the change-event poll (e.g. SQS) used for event-driven refresh |

```properties
otto.config.refresh.interval=PT1M
otto.config.refresh.poll.interval=PT15S
```

The same property names apply to both the Spring and Helidon integrations. The configured value is also used as the initial delay, so the first refresh happens one interval after startup.

## Metrics

Otto Config exposes a pluggable metrics hook, `de.otto.config.core.metrics.ConfigMetrics`, so you can observe source loads, HTTP calls, and refresh cycles without coupling the library to any specific metrics backend. All methods are no-ops by default; implement only what you need.

### Interface Overview

```java
public interface ConfigMetrics {
    void sourceRequested(String source, CacheResult result);
    void sourceLoaded(String source, Duration duration, boolean empty);
    void sourceLoadFailed(String source, Duration duration, Throwable error);
    void httpRequest(String client, String method, int status, Duration duration);
    void refresh(RefreshType type, Duration duration);
    void changeEventsReceived(int count);
}
```

| Event | When it fires |
|---|---|
| `sourceRequested` | Every time a source is asked for its value, tagged with a `CacheResult`: `HIT` (served from cache, no load), `MISS` (cache was empty, had to load), or `REFRESH` (load forced regardless of cache state). |
| `sourceLoaded` | A source `load()` call succeeded. `empty` results are **not** cached, so the next request for that source is reported as `MISS` again. |
| `sourceLoadFailed` | A source `load()` call threw. The previously cached value (if any) keeps being served; otherwise the source's empty value is returned. |
| `httpRequest` | An HTTP call made by a built-in REST client (e.g. Vault). `status` is `-1` if no response was received at all. |
| `refresh` | A refresh cycle completed, tagged `FULL` (the scheduled `otto.config.refresh.interval` cycle) or `POLL` (the change-event poll). `POLL` is only recorded when change notifications are enabled and at least one listener is registered — otherwise `pollAndRefresh()` is a no-op and nothing is recorded. |
| `changeEventsReceived` | Change-event messages were received from the change-notification transport (e.g. SQS), with the batch size. |

### Registering an Implementation

Two ways to activate a `ConfigMetrics` implementation (both require metrics to be [enabled](#enabling-metrics), see below):

1. **`META-INF/services`** — add a file `META-INF/services/de.otto.config.core.metrics.ConfigMetrics` listing your implementation's fully-qualified class name(s). All discovered implementations are fanned out to; otto-config is unaware of registration order.
2. **Programmatic** — call `ConfigMetricsRegistry.register(new MyConfigMetrics())` at startup (e.g. from a `@PostConstruct` or `@Bean` initializer). This replaces whatever was discovered via `META-INF/services`.

If nothing is registered or discoverable — or metrics are disabled, which is the default — `ConfigMetricsRegistry.get()` returns `ConfigMetrics.NOOP` and all calls are free no-ops; this is the silent default, no error is logged beyond a `DEBUG` line.

Implementations **must be thread-safe and fast** — they are invoked on the hot path of configuration access. Any `Throwable` thrown by an implementation is caught and logged by otto-config; it never breaks configuration loading or propagates to your application.

### Enabling Metrics

Metrics are **disabled by default** (opt-in) — both `ConfigMetricsRegistry`'s own default and `Context`'s. Turn them on with the `otto.config.metrics.enabled` property (default `false`), read once in `Context`'s constructor — before sources are created — the same way `otto.config.aws.change.notifications.enabled` is read. This works from plain Java (`Configuration`/`ConfigurationCache`), Spring (`application.properties`/`Environment`), and Helidon (MicroProfile `Config`), since all three feed into the same `Configuration` passed to `Context`.

```properties
otto.config.metrics.enabled=true
```

While disabled (the default, including before any `Context` is built, e.g. if you call `ConfigMetricsRegistry.get()` directly), `ConfigMetricsRegistry.get()` always returns `ConfigMetrics.NOOP`, regardless of any registered or discoverable implementation — no discovery is performed at all. This also applies to `ConfigMetricsRegistry.register(...)`: registering an implementation stores it, but `get()` still returns `ConfigMetrics.NOOP` until metrics are enabled. Once enabled, discovery runs (or a previously/subsequently registered implementation takes effect). A `null` `Configuration` is treated the same as the property being unset. The toggle is process-wide and a `Context` can only switch it on: a later `Context` without the property (e.g. a secondary one created for the REST endpoint) does not disable metrics again. To switch them off programmatically, call `ConfigMetricsRegistry.setEnabled(false)`.

### Discovery Robustness

`META-INF/services` discovery is defensive: each provider is loaded individually, and a provider that fails to resolve or instantiate — e.g. a stale class name, or `MicrometerConfigMetrics` registered while Micrometer is missing from the classpath (`NoClassDefFoundError`) — is skipped with a `WARN` log, while the remaining, working providers are still loaded and fanned out to. Discovery never throws and never prevents configuration loading.

### Micrometer Adapter

otto-config ships a ready-to-use adapter, `de.otto.config.integration.micrometer.MicrometerConfigMetrics`, backed by [Micrometer](https://micrometer.io/). It is **not** auto-registered — opt in via `META-INF/services` or `ConfigMetricsRegistry.register(...)`:

```java
ConfigMetricsRegistry.register(new MicrometerConfigMetrics(myMeterRegistry));
```

The no-arg constructor binds to `Metrics.globalRegistry`, which works even before a Spring Boot (or other DI) application context exists, since Spring Boot binds its auto-configured `MeterRegistry` to the global registry by default. This means metrics recorded during early startup are not lost once your application's registry is wired up.

| Metric | Type | Tags |
|---|---|---|
| `otto.config.source.requests` | Counter | `source`, `result` (`hit`\|`miss`\|`refresh`) |
| `otto.config.source.loads` | Timer | `source`, `outcome` (`success`\|`empty`\|`failure`), `exception` (simple class name, or `none`) |
| `otto.config.http.requests` | Timer | `client`, `method`, `status` (HTTP status, or `none` if no response) |
| `otto.config.refresh` | Timer | `type` (`full`\|`poll`) |
| `otto.config.change.events` | Counter | — |

The library depends on Micrometer only as a `compileOnly`/`testImplementation` dependency, so it does not pull Micrometer into your application unless you use this adapter.

## 🔑 REST API

Spring and Helidon applications can optionally expose configuration values through a REST API using the built-in `SpringConfigurationEndpoint` (for Spring) or `HelidonConfigurationEndpoint` (for Helidon) classes. This capability enables both the current application and any additional applications you specify to serve configuration data via HTTP endpoints. It is especially useful for non-Java clients—such as frontend applications or services in other languages—that need access to centralized configuration without direct Java integration.

**Available Endpoints:**
```shell
# Configuration
GET /configs                   # Returns all properties for the current application
GET /configs/{key}             # Returns the property value for the current application
GET /{app}/configs             # Returns all properties for the specified application
GET /{app}/configs/{key}       # Returns the property value for a specified application
```

**Enabling the Endpoint:**

To activate the REST endpoints, add this property to your application configuration:

```properties
otto.config.endpoint.configs.enabled=true      # Enable configuration endpoint
```

**Exposing Multiple Applications:**

To expose configuration values for additional applications managed by Otto Config, specify a comma-separated list of app names in your configuration:

```properties
otto.config.endpoint.configs.apps=app1,app2,app3
```

This enables the REST endpoints to serve configuration data for each listed application, allowing centralized access across multiple services.

**Setting SSM Path Prefix Per App:**

If you want to filter SSM parameters by path for each app, specify a prefix property for each app:

```properties
app1.otto.config.aws.ssm.path.prefix=/service/app1
app2.otto.config.aws.ssm.path.prefix=/service/app2
app3.otto.config.aws.ssm.path.prefix=/service/app3
```

If no app-specific prefix is set, Otto Config will fall back to the default SSM path prefix as described in the [AWS Parameter Store](#-aws-parameter-store) section.

> **Security Note:** 
> * Secret configuration values (such as those from AWS Secrets Manager or SSM SecureString) are **automatically filtered out** from all REST endpoints for security purposes.
> * Be sure to secure these endpoints appropriately in your application (e.g., with authentication, authorization, or network restrictions) to prevent unauthorized outside access to your configuration data.

### Securing the Endpoint

Otto Config does not ship any authentication for the REST API — since `ConfigurationEndpoint` is a library-provided class, you can't annotate it directly, so the endpoint should be secured at the routing/web-server layer using path-based rules instead. Below are examples for both frameworks.

#### Spring

Add `spring-boot-starter-security` to your project and restrict the `/configs/**` paths with a dedicated `SecurityFilterChain`:

```java
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;

import static org.springframework.security.config.Customizer.withDefaults;

@Configuration
public class ConfigEndpointSecurityConfig {

    @Bean
    public SecurityFilterChain configEndpointSecurityFilterChain(HttpSecurity http) throws Exception {
        http.securityMatcher("/configs/**", "/*/configs/**")
            .authorizeHttpRequests(auth -> auth.anyRequest().hasRole("CONFIG_READER"))
            .httpBasic(withDefaults()); // swap for oauth2ResourceServer(...) to validate a JWT instead
        return http.build();
    }
}
```

Grant the `CONFIG_READER` role to a basic-auth user in `application.properties`, or swap `httpBasic(...)` for `oauth2ResourceServer(...)` if you're already authenticating other endpoints with OAuth2/JWT.

#### Helidon

Add `helidon-security` together with a provider (e.g. `helidon-security-providers-http-auth` for basic auth, or `helidon-security-providers-jwt` for JWT) as dependencies, then constrain the `/configs` paths via config — Helidon's web server security integration applies these rules to matching paths regardless of which class serves them:

```properties
security.providers.0.http-basic-auth.realm=otto-config
security.providers.0.http-basic-auth.users.0.login=config-reader
security.providers.0.http-basic-auth.users.0.password=${CONFIG_READER_PASSWORD}
security.providers.0.http-basic-auth.users.0.roles.0=config-reader

security.web-server.paths.0.path=/configs
security.web-server.paths.0.path-suffix=/*
security.web-server.paths.0.methods.0=GET
security.web-server.paths.0.authenticate=true
security.web-server.paths.0.roles-allowed.0=config-reader
```

Adjust the `path`/`path-suffix` pair (or add a second entry) to also cover the `/{app}/configs` variants if you expose additional apps via `otto.config.endpoint.configs.apps`.

#### Go (plain net/http)

`endpoint.Handler.Mux()` returns a plain `*http.ServeMux`; wrap it with your own middleware before mounting it, the same way you would secure any other route:

```go
import (
	"net/http"

	"github.com/otto-de/otto-config/go/endpoint"
)

func requireConfigReader(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		user, pass, ok := r.BasicAuth()
		if !ok || user != "config-reader" || pass != os.Getenv("CONFIG_READER_PASSWORD") {
			w.Header().Set("WWW-Authenticate", `Basic realm="otto-config"`)
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		next.ServeHTTP(w, r)
	})
}

handler, err := endpoint.NewHandler(ctx)
if err != nil {
	log.Fatal(err)
}
http.Handle("/", requireConfigReader(handler.Mux()))
```

Swap the basic-auth check for JWT validation, an API key header, or an mTLS peer-certificate check as needed.

#### Go (gin)

`ginconfig.RegisterRoutes` accepts any `gin.IRoutes`, so pass a `router.Group` with your auth middleware attached instead of the top-level engine:

```go
import (
	"github.com/gin-gonic/gin"

	ginconfig "github.com/otto-de/otto-config/go/integration/gin"
)

router := gin.Default()
secured := router.Group("/", gin.BasicAuth(gin.Accounts{
	"config-reader": os.Getenv("CONFIG_READER_PASSWORD"),
}))
if _, err := ginconfig.RegisterRoutes(secured, ctx); err != nil {
	log.Fatal(err)
}
```

## Adding Custom Sources

Otto Config can be extended to support additional configuration sources beyond those provided out of the box. This section describes how to implement and register a custom source—such as one backed by DynamoDB—so that its configuration data is seamlessly integrated into Otto Config's unified configuration system.

### 1. Implement Your Custom Source

Create a class that extends the `PropertySource` abstract class. For example, here's how you might create a custom source that loads properties from DynamoDB:

```java
package com.mycompany.source;

import de.otto.config.domain.Properties;
import de.otto.config.source.PropertySource;

@Slf4j
@Builder
public class DynamoDbSource extends PropertySource {
    private final DynamoDbClient dynamoDbClient;
    private final String tableName;
    private final String environment;

    @Override
    public Properties load() throws SourceException {
        // Load configuration from DynamoDB
        Map<String, String> properties = new HashMap<>();
        try {
            // ... implementation details
            return new Properties(properties);
        } catch (Exception e) {
            throw new SourceException("Unable to load DynamoDB data.", e);
        }
    }
}
```

### 2. Register Your Source with Otto Config

You can register your custom source in two ways:

#### Option 1: Static Registration (SPI via Factory Class)

1. **Implement a Factory Class**

    Create a class that implements `SourceFactory` and provides a static factory method annotated with `@SourceCreator`. The annotation value is the unique name for your source (e.g., `"dynamodb"`):

    ```java
    package com.mycompany.config;

    import de.otto.config.core.Context;
    import de.otto.config.source.SourceFactory;

    @Slf4j
    public class MySourceFactory implements SourceFactory {

        @SourceCreator("aws.dynamodb")
        public static Source<Properties> createDynamoDbSource(Context context) {
            return DynamoDbSource.builder()
                                 .dynamoDbClient(DynamoDbClient.builder().build())
                                 .tableName("table_name")
                                 .environment(context.getApplicationConfiguration().getValue("environment"))
                                 .build();
        }
    }
    ```

    > **Tip:** To share a client instance (like `DynamoDbClient`) across sources, use the context's client registry `registerIfAbsent` method:

    ```java
    DynamoDbClient dynamoDbClient = context.getClientRegistry().registerIfAbsent(DynamoDbClient.class,
                                                                                 () -> DynamoDbClient.builder().build());
    ```

    > **Tip:** To make your source more flexible for local development and testing, consider checking for a local profile and falling back to a file source (such as `properties.json`) when appropriate using the `CoreSourceFactory` class:

    ```java
    if (CoreSourceFactory.isLocalProfile(context.getProfile())) {
        return CoreSourceFactory.createFileSource(context);
    }
    ```

2. **Register the Factory with SPI**

    Create a file at:

    ```
    resources/META-INF/services/source.core.de.otto.config.SourceFactory
    ```

    Add your factory class's fully qualified name:

    ```
    com.mycompany.config.MySourceFactory
    ```

3. **Enable Your Source in Configuration**

    Add your source's name to the `otto.config.sources.enabled` property:

    ```properties
    otto.config.sources.enabled=aws.appconfig.properties,aws.appconfig.toggles,aws.secrets,aws.ssm,aws.dynamodb
    ```

#### Option 2: Dynamic Registration (At Runtime)

If your source needs runtime parameters or should only be added conditionally, register it dynamically:

```java
// Example: Registering a custom source at runtime
import de.otto.config.core.Context;
import de.otto.config.provider.ConfigurationProvider;

// Inject Context for use in building your source
@Autowired // or @Inject
private Context context;

// Inject ConfigurationProvider
@Autowired // or @Inject
private ConfigurationProvider configurationProvider;

// Register the source with ConfigurationProvider
DynamoDbSource dynamoDbSource = DynamoDbSource.builder()
                                              .dynamoDbClient(DynamoDbClient.builder().build())
                                              .tableName("my-table")
                                              .environment(context.getApplicationConfiguration().getValue("environment"))
                                              .build();
configurationProvider.addSource(dynamoDbSource);
```

With either approach, Otto Config will merge your custom source's data into the unified configuration, making it available alongside all other sources.

### Go

Go has no SPI/annotation-processing equivalent, so both "static" and "dynamic" registration use the same `RegisterSourceFactory` function -- the difference is only *when* you call it.

#### 1. Implement your custom Source

Embed `*ottoconfig.CachedSource` (which supplies caching, `Load`, `Empty`, and sensible `HasSecrets`/`OnChanged`/`PullRefreshEnabled` defaults) and provide a `Kind()`:

```go
package dynamodbsource

import (
	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/domain"
)

type Source struct {
	*ottoconfig.CachedSource

	client    *dynamodb.Client
	tableName string
}

var _ ottoconfig.Source = (*Source)(nil)

func New(client *dynamodb.Client, tableName string) *Source {
	s := &Source{client: client, tableName: tableName}
	s.CachedSource = ottoconfig.NewCachedSource(s.load, func() ottoconfig.RawConfig { return domain.EmptyProperties() })
	return s
}

func (s *Source) Kind() string { return domain.PropertiesKind }

func (s *Source) load() (ottoconfig.RawConfig, error) {
	properties := map[string]string{}
	// ... scan/query s.tableName via s.client and populate properties ...
	return domain.NewProperties(properties), nil
}
```

#### 2a. Static registration (auto-discovered via `otto.config.sources.enabled`)

Register a factory from the package's `init()` function -- consumers then just blank-import the package:

```go
func init() {
	ottoconfig.RegisterSourceFactory("aws.dynamodb", func(ctx *ottoconfig.Context) (ottoconfig.Source, error) {
		client := ottoconfig.GetOrRegisterClient(ctx.ClientRegistry(), func() *dynamodb.Client {
			return dynamodb.NewFromConfig(awsCfg)
		})
		tableName := ctx.Configuration().GetValueOr("otto.config.aws.dynamodb.table.name", "config")
		return New(client, tableName), nil
	})
}
```

```go
import (
	_ "com.mycompany/dynamodbsource"
)

// otto.config.sources.enabled=aws.appconfig.properties,aws.appconfig.toggles,aws.secrets,aws.ssm,aws.dynamodb
```

#### 2b. Dynamic registration (at runtime)

If the source needs runtime-only parameters, skip `RegisterSourceFactory`/`init()` entirely and register the instance directly with a `Provider`:

```go
provider := ottoconfig.NewConfigurationProvider(ctx)
provider.AddSource(dynamodbsource.New(client, "my-table"))
```

`AddSource` registers the source with the `Context`'s `SourceRegistry` and immediately triggers a refresh, so the new data is merged into the unified configuration right away.

## Implementing a Custom Provider

In some cases, you may want to implement your own `Provider<T>` to handle custom data types or specialized configuration needs within your application or service. For instance, you might need to load configuration for internal analytics, auditing, or integration with external systems.

To achieve this, define your own custom type (e.g., `MyCustomType`) and create a new source for it. Instead of implementing `PropertySource`, use the generic `Source<T>` interface with your custom type. For detailed steps on registering your source, refer to [Register Your Source with Otto Config](#2-register-your-source-with-otto-config).

### 1. Create Custom Source for Custom Type

After defining your custom type (e.g., `MyCustomType`), implement a custom source that loads and provides instances of this type:

```java
package com.mycompany.sources;

import de.otto.config.core.Context;
import de.otto.config.source.Source;
import com.mycompany.domain.MyCustomType;
import lombok.Builder;

import java.util.Map;

@Builder
public class MyCustomTypeSource implements Source<MyCustomType> {
  private final Context context;

  @Override
  public Map<String, MyCustomType> load() throws SourceException {
    // Load your custom data here (e.g., from a database, API, or file)
    // Example:
    Map<String, MyCustomType> data = Map.of(
      "exampleKey", new MyCustomType(/* ... */)
    );
    return data;
  }
}
```

Then register the source with Otto Config as normal (see [Register Your Source with Otto Config](#2-register-your-source-with-otto-config)).

### 2. Create Custom Provider

Implement your custom provider by extending the `Provider<T>` abstract class, parameterized with your custom type:

```java
package com.mycompany.providers;

import java.util.Map;
import de.otto.config.core.Context;
import de.otto.config.provider.Provider;
import com.mycompany.domain.MyCustomType;
import lombok.Builder;

public class MyCustomProvider extends Provider<MyCustomType> {

    @Builder
    public MyCustomProvider(Context context) {
        // Pass a transformer function and a list of supported types to the base Provider constructor.
        // This enables your provider to handle values of MyCustomType and expose them via the unified API.
        super(context, List.of(MyCustomType.class), MyCustomType.class::cast, false);
    }
}
```

### 3. Register Your Provider as a Bean (Spring/Helidon)

To use your custom provider in a dependency injection framework like Spring or Helidon, define it as a bean and inject the `Context` into its constructor.

#### Spring Example

```java
import com.mycompany.providers.MyCustomProvider;
import de.otto.config.core.Context;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class MyCustomProviderConfig {

  @Bean
  public MyCustomProvider myCustomProvider(Context context) {
    return MyCustomProvider.builder()
                           .context(context)
                           .build();
  }
}
```

#### Helidon Example

```java
import com.mycompany.providers.MyCustomProvider;
import de.otto.config.core.Context;
import jakarta.enterprise.context.ApplicationScoped;
import jakarta.enterprise.inject.Produces;

@ApplicationScoped
public class MyCustomProviderProducer {

  @Produces
  public MyCustomProvider myCustomProvider(Context context) {
    return MyCustomProvider.builder()
                           .context(context)
                           .build();
  }
}
```

You can now inject `MyCustomProvider` wherever needed in your application and use it to access your custom configuration values. For example, to retrieve a value of type `MyCustomType` under the `exampleKey` key:

```java
MyCustomType value = myCustomProvider.getValue("exampleKey");
```

This approach allows you to seamlessly access your custom configuration data throughout your application using your custom provider.

### Go

`Provider[T]` is already generic, so there's no subclassing step -- constructing one *is* implementing a custom provider. Supply the `RawConfig` kinds to aggregate and a transformer from `any` to your type:

```go
package myprovider

import (
	ottoconfig "github.com/otto-de/otto-config/go"
)

type MyCustomType struct {
	// ...
}

func NewMyCustomProvider(ctx *ottoconfig.Context) *ottoconfig.Provider[MyCustomType] {
	return ottoconfig.NewProvider[MyCustomType](
		ctx,
		nil,                       // sources already registered elsewhere; pass some here to register them too
		[]string{"my-custom-kind"}, // RawConfig.Kind() values to aggregate
		func(v any) MyCustomType { return v.(MyCustomType) },
		false, // normalizeKeys
	)
}
```

```go
provider := myprovider.NewMyCustomProvider(ctx)
value := provider.GetValueOr("exampleKey", MyCustomType{})
```

`NewProvider` registers itself with `ctx.ProviderRegistry()` and performs an initial `Refresh()`, exactly like `NewConfigurationProvider` (which is itself just `NewProvider[string]` with `properties`/`toggles` kinds and a `fmt.Sprint` transformer).
