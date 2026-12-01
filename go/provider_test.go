package ottoconfig

import (
	"fmt"
	"testing"

	"github.com/otto-de/otto-config/go/domain"
)

// mutableSource is a Source whose loaded values can be changed between
// refreshes, counting how often it was actually loaded.
type mutableSource struct {
	*CachedSource
	kind       string
	hasSecrets bool
	values     map[string]any
	loads      int
}

func newMutableSource(kind string, hasSecrets bool, values map[string]any) *mutableSource {
	s := &mutableSource{kind: kind, hasSecrets: hasSecrets, values: values}
	s.CachedSource = NewCachedSource(func() (RawConfig, error) {
		s.loads++
		copied := make(fakeRawConfig, len(s.values))
		for k, v := range s.values {
			copied[k] = v
		}
		return copied, nil
	}, func() RawConfig { return fakeRawConfig(nil) })
	return s
}

func (s *mutableSource) Kind() string     { return s.kind }
func (s *mutableSource) HasSecrets() bool { return s.hasSecrets }

func newTestContext(t *testing.T, opts ...ContextOption) *Context {
	t.Helper()
	ctx, err := NewContext("test-app", opts...)
	if err != nil {
		t.Fatalf("unexpected error creating context: %v", err)
	}
	return ctx
}

func TestConfigurationProvider_AggregatesPropertiesAndTogglesOnly(t *testing.T) {
	ctx := newTestContext(t)
	props := newMutableSource(domain.PropertiesKind, false, map[string]any{"name": "otto"})
	toggles := newMutableSource(domain.TogglesKind, false, map[string]any{"feature": true})
	other := newMutableSource("something-else", false, map[string]any{"ignored": "x"})

	provider := NewConfigurationProvider(ctx, props, toggles, other)

	if got, _ := provider.GetValue("name"); got != "otto" {
		t.Errorf("expected name=otto, got %q", got)
	}
	if got, _ := provider.GetValue("feature"); got != "true" {
		t.Errorf("expected toggle value stringified to \"true\", got %q", got)
	}
	if provider.ContainsKey("ignored") {
		t.Error("expected sources of other kinds to be filtered out")
	}
}

func TestProvider_RefreshReloadsButRefreshInPlaceDoesNot(t *testing.T) {
	ctx := newTestContext(t)
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v1"})
	provider := NewConfigurationProvider(ctx, src)
	loadsAfterCreate := src.loads

	src.values = map[string]any{"k": "v2"}
	provider.RefreshInPlace()
	if got, _ := provider.GetValue("k"); got != "v1" || src.loads != loadsAfterCreate {
		t.Fatalf("RefreshInPlace must use the cached value without reloading, got %q after %d loads", got, src.loads)
	}

	provider.Refresh()
	if got, _ := provider.GetValue("k"); got != "v2" {
		t.Fatalf("Refresh must reload sources, got %q", got)
	}
}

func TestProvider_ExcludeSecretsFromContext(t *testing.T) {
	ctx := newTestContext(t, WithExcludeSecrets(true))
	secret := newMutableSource(domain.PropertiesKind, true, map[string]any{"password": "shh"})
	plain := newMutableSource(domain.PropertiesKind, false, map[string]any{"user": "otto"})

	provider := NewConfigurationProvider(ctx, secret, plain)

	if provider.ContainsKey("password") {
		t.Error("expected secret property to be excluded")
	}
	if !provider.ContainsKey("user") {
		t.Error("expected non-secret property to be present")
	}
}

func TestProvider_AddSourceRegistersAndRefreshes(t *testing.T) {
	ctx := newTestContext(t)
	provider := NewConfigurationProvider(ctx)
	if !provider.IsEmpty() {
		t.Fatal("expected provider without sources to be empty")
	}

	provider.AddSource(newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v"}))

	if got, _ := provider.GetValue("k"); got != "v" {
		t.Fatalf("expected added source to be aggregated, got %q", got)
	}
	if len(ctx.SourceRegistry().Values()) != 1 {
		t.Fatal("expected added source to be registered with the context")
	}
}

func TestProvider_AsMapIsACopy(t *testing.T) {
	ctx := newTestContext(t)
	provider := NewConfigurationProvider(ctx, newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v"}))

	m := provider.AsMap()
	if m["k"] != "v" {
		t.Fatalf("expected k=v, got %v", m)
	}
	m["k"] = "mutated"
	if got, _ := provider.GetValue("k"); got != "v" {
		t.Fatal("AsMap must return a copy")
	}
}

func TestProvider_RegisteredWithContextAndRefreshedByIt(t *testing.T) {
	ctx := newTestContext(t)
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v1"})
	provider := NewConfigurationProvider(ctx, src)

	src.values = map[string]any{"k": "v2"}
	ctx.Refresh()

	if got, _ := provider.GetValue("k"); got != "v2" {
		t.Fatalf("expected Context.Refresh to refresh the provider, got %q", got)
	}
}

func TestProvider_NormalizedKeysAreRelaxedBound(t *testing.T) {
	ctx := newTestContext(t)
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"/svc/some_key": "v"})
	provider := NewConfigurationProvider(ctx, src)

	if got, _ := provider.GetValue("svc.some.key"); got != "v" {
		t.Fatalf("expected normalized key svc.some.key, got %q (properties: %v)", got, provider.Properties())
	}
}

func TestProvider_CustomTransformer(t *testing.T) {
	ctx := newTestContext(t)
	src := newMutableSource(domain.PropertiesKind, false, map[string]any{"n": 3})

	provider := NewProvider[int](ctx, []Source{src}, []string{domain.PropertiesKind},
		func(v any) int { return v.(int) * 2 }, false)

	if got, _ := provider.GetValue("n"); got != 6 {
		t.Fatalf("expected transformed value 6, got %d (%s)", got, fmt.Sprint(provider.Properties()))
	}
}
