package ottoconfig

import "testing"

func TestRefreshableProperty_TypedValues(t *testing.T) {
	cfg := NewCacheWithProperties(map[string]string{"port": "8080", "ratio": "0.5", "on": "true", "name": "otto"})

	if p := NewRefreshableProperty[int]("port", cfg); p.IsEmpty() || p.Value() != 8080 {
		t.Errorf("expected port=8080, got %d (empty=%v)", p.Value(), p.IsEmpty())
	}
	if p := NewRefreshableProperty[float64]("ratio", cfg); p.Value() != 0.5 {
		t.Errorf("expected ratio=0.5, got %v", p.Value())
	}
	if p := NewRefreshableProperty[bool]("on", cfg); !p.Value() {
		t.Error("expected on=true")
	}
	if p := NewRefreshableProperty[string]("name", cfg); p.Value() != "otto" {
		t.Errorf("expected name=otto, got %q", p.Value())
	}
}

func TestRefreshableProperty_MissingOrUnparsableIsEmpty(t *testing.T) {
	cfg := NewCacheWithProperties(map[string]string{"port": "not-a-number"})

	if p := NewRefreshableProperty[int]("missing", cfg); !p.IsEmpty() {
		t.Error("expected missing key to yield an empty property")
	}
	if p := NewRefreshableProperty[int]("port", cfg); !p.IsEmpty() || p.Value() != 0 {
		t.Errorf("expected unparsable value to yield an empty property, got %d", p.Value())
	}
}

func TestRefreshableProperty_RefreshPicksUpChangesAndRemovals(t *testing.T) {
	cfg := NewCacheWithProperties(map[string]string{"k": "1"})
	p := NewRefreshableProperty[int]("k", cfg)

	cfg.SetProperties(map[string]string{"k": "2"})
	p.Refresh()
	if p.Value() != 2 {
		t.Fatalf("expected refreshed value 2, got %d", p.Value())
	}

	cfg.SetProperties(map[string]string{})
	p.Refresh()
	if !p.IsEmpty() || p.Value() != 0 {
		t.Fatalf("expected property to become empty after its key was removed, got %d", p.Value())
	}
}

func TestNewProperty_HoldsValue(t *testing.T) {
	p := NewProperty("x")
	if p.IsEmpty() || p.Value() != "x" {
		t.Fatalf("expected non-empty property holding x, got %q", p.Value())
	}
}

func TestRegisterRefreshableProperty_ReusesInstanceAndRefreshesWithContext(t *testing.T) {
	ctx := newTestContext(t)
	cfg := NewCacheWithProperties(map[string]string{"k": "1"})
	ctx.SetConfiguration(cfg)

	p1 := RegisterRefreshableProperty[int](ctx, "k")
	p2 := RegisterRefreshableProperty[int](ctx, "k")
	if p1 != p2 {
		t.Fatal("expected the same instance for the same key")
	}

	cfg.SetProperties(map[string]string{"k": "5"})
	ctx.Refresh()
	if p1.Value() != 5 {
		t.Fatalf("expected Context.Refresh to refresh registered property, got %d", p1.Value())
	}
}

func TestRefreshablePropertyVersion_SplitsAndRefreshes(t *testing.T) {
	cfg := NewCacheWithProperties(map[string]string{"secret": "new, old"})
	v := NewRefreshablePropertyVersion("secret", cfg)

	if got, ok := v.Current(); !ok || got != "new" {
		t.Errorf("expected current=new, got (%q, %v)", got, ok)
	}
	if got, ok := v.Previous(); !ok || got != "old" {
		t.Errorf("expected previous=old, got (%q, %v)", got, ok)
	}

	cfg.SetProperties(map[string]string{"secret": "only"})
	v.Refresh()
	if _, ok := v.Previous(); ok {
		t.Error("expected no previous version after refresh")
	}
	if got := v.Versions(); len(got) != 1 || got[0] != "only" {
		t.Errorf("expected [only], got %v", got)
	}

	cfg.SetProperties(nil)
	v.Refresh()
	if !v.IsEmpty() {
		t.Error("expected empty versions when the key is missing")
	}
	if _, ok := v.Current(); ok {
		t.Error("expected no current version when empty")
	}
}

func TestPropertyVersion_VersionsReturnsCopy(t *testing.T) {
	input := []string{"a", "b"}
	pv := NewPropertyVersion(input)
	input[0] = "mutated"
	pv.Versions()[1] = "mutated"

	if got := pv.Versions(); got[0] != "a" || got[1] != "b" {
		t.Fatalf("expected PropertyVersion to be isolated from caller slices, got %v", got)
	}
}
