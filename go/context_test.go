package ottoconfig

import (
	"errors"
	"testing"

	"github.com/otto-de/otto-config/go/domain"
)

func TestContext_IsLocalProfile(t *testing.T) {
	cases := map[string]bool{
		"":                 true,
		"local":            true,
		"LOCAL":            true,
		"Test":             true,
		"integration-test": true,
		"default":          false,
		"production":       false,
	}
	for profile, want := range cases {
		ctx := newTestContext(t, WithProfile(profile))
		if got := ctx.IsLocalProfile(); got != want {
			t.Errorf("IsLocalProfile(%q) = %v, want %v", profile, got, want)
		}
	}
}

func TestFrom_UsesDefaultProfileAndEmptyConfiguration(t *testing.T) {
	ctx, err := From("my-app")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if ctx.AppName() != "my-app" || ctx.Profile() != "default" {
		t.Fatalf("unexpected app/profile: %q/%q", ctx.AppName(), ctx.Profile())
	}
	if !ctx.Configuration().IsEmpty() {
		t.Fatal("expected an empty bootstrap configuration")
	}
}

func TestFromWithConfiguration_SetsProfileAndConfiguration(t *testing.T) {
	cfg := NewCacheWithProperties(map[string]string{"k": "v"})
	ctx, err := FromWithConfiguration("my-app", "production", cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if ctx.Profile() != "production" {
		t.Fatalf("unexpected profile %q", ctx.Profile())
	}
	if got, _ := ctx.Configuration().GetValue("k"); got != "v" {
		t.Fatalf("expected configuration to be used, got %q", got)
	}
}

func TestContext_SetConfigurationReplacesBootstrapConfiguration(t *testing.T) {
	ctx := newTestContext(t)
	ctx.SetConfiguration(NewCacheWithProperties(map[string]string{"k": "v"}))

	if got, _ := ctx.Configuration().GetValue("k"); got != "v" {
		t.Fatalf("expected replaced configuration, got %q", got)
	}
}

var (
	registrySeenByFactory *SourceRegistry
	errFailingFactory     = errors.New("boom")
)

func init() {
	RegisterSourceFactory("test.discover.first", func(ctx *Context) (Source, error) {
		registrySeenByFactory = ctx.SourceRegistry()
		return newMutableSource(domain.PropertiesKind, false, map[string]any{"first": "1"}), nil
	})
	RegisterSourceFactory("test.discover.second", func(ctx *Context) (Source, error) {
		return newMutableSource(domain.PropertiesKind, false, map[string]any{"second": "2"}), nil
	})
	RegisterSourceFactory("test.discover.failing", func(ctx *Context) (Source, error) {
		return nil, errFailingFactory
	})
}

func TestNewContext_DiscoversEnabledSourcesInOrder(t *testing.T) {
	registrySeenByFactory = nil

	ctx := newTestContext(t, WithConfiguration(NewCacheWithProperties(map[string]string{
		"otto.config.sources.enabled": " test.discover.second , test.discover.first ,unknown.source",
	})))

	if registrySeenByFactory == nil {
		t.Fatal("expected the source registry to be reachable from factories during discovery")
	}
	sources := ctx.SourceRegistry().Values()
	if len(sources) != 2 {
		t.Fatalf("expected 2 discovered sources (unknown ids are skipped), got %d", len(sources))
	}
	if _, ok := sources[0].GetOrLoad(false).Values()["second"]; !ok {
		t.Fatal("expected sources in declaration order of the enabled list")
	}
}

func TestNewContext_FactoryErrorIsReported(t *testing.T) {
	_, err := NewContext("app", WithConfiguration(NewCacheWithProperties(map[string]string{
		"otto.config.sources.enabled": "test.discover.failing",
	})))
	if !errors.Is(err, errFailingFactory) {
		t.Fatalf("expected the factory error to be wrapped, got %v", err)
	}
}

type countingListener struct{ polls int }

func (l *countingListener) PollAndRefresh() { l.polls++ }

var testListener = &countingListener{}

func init() {
	RegisterChangeListenerFactory(func(ctx *Context) (ChangeListener, bool, error) {
		switch GetValueAsStringOr(ctx.Configuration(), "test.listener", "") {
		case "enabled":
			return testListener, true, nil
		case "failing":
			return nil, false, errors.New("listener boom")
		}
		return nil, false, nil
	})
}

func TestContext_PollAndRefreshIsNoOpWithoutListeners(t *testing.T) {
	ctx := newTestContext(t)
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v1"})
	provider := NewConfigurationProvider(ctx, src)

	src.values = map[string]any{"k": "v2"}
	ctx.PollAndRefresh()

	if got, _ := provider.GetValue("k"); got != "v1" {
		t.Fatalf("expected no refresh without change listeners, got %q", got)
	}
}

func TestContext_PollAndRefreshPollsListenersAndRefreshesInPlace(t *testing.T) {
	testListener.polls = 0
	ctx := newTestContext(t, WithConfiguration(NewCacheWithProperties(map[string]string{"test.listener": "enabled"})))
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v1"})
	provider := NewConfigurationProvider(ctx, src)
	loads := src.loads

	src.values = map[string]any{"k": "v2"}
	ctx.PollAndRefresh()

	if testListener.polls != 1 {
		t.Fatalf("expected the listener to be polled once, got %d", testListener.polls)
	}
	if src.loads != loads {
		t.Fatal("expected an in-place refresh that doesn't force-reload sources")
	}
	if got, _ := provider.GetValue("k"); got != "v1" {
		t.Fatalf("expected cached value after in-place refresh, got %q", got)
	}
}

func TestNewContext_ChangeListenerFactoryErrorIsReported(t *testing.T) {
	_, err := NewContext("app", WithConfiguration(NewCacheWithProperties(map[string]string{"test.listener": "failing"})))
	if err == nil {
		t.Fatal("expected the change listener factory error to be returned")
	}
}
