package ottoconfig

import (
	"testing"

	"github.com/otto-de/otto-config/go/domain"
)

type eventSource struct {
	*mutableSource
	matches bool
}

func (e *eventSource) OnChanged(ChangeEvent) bool { return e.matches }

type testEvent struct{}

func (testEvent) EventSource() string { return "test" }
func (testEvent) DetailType() string  { return "test" }

func TestCombinedPropertiesSource_UnionsChildrenLaterWins(t *testing.T) {
	first := newMutableSource(domain.PropertiesKind, false, map[string]any{"a": "1", "shared": "first"})
	second := newMutableSource(domain.PropertiesKind, false, map[string]any{"b": "2", "shared": "second"})

	combined := NewCombinedPropertiesSource([]Source{first, second})
	got := combined.GetOrLoad(true).Values()

	if got["a"] != "1" || got["b"] != "2" {
		t.Fatalf("expected union of children, got %v", got)
	}
	if got["shared"] != "second" {
		t.Fatalf("expected later child to win on collision (like Java's putAll), got %v", got["shared"])
	}
	if combined.Kind() != domain.PropertiesKind {
		t.Fatalf("expected %q kind, got %q", domain.PropertiesKind, combined.Kind())
	}
}

func TestCombinedPropertiesSource_ForceReloadsChildren(t *testing.T) {
	child := newMutableSource(domain.PropertiesKind, false, map[string]any{"k": "v1"})
	combined := NewCombinedPropertiesSource([]Source{child})
	combined.GetOrLoad(true)

	child.values = map[string]any{"k": "v2"}
	if got := combined.GetOrLoad(true).Values()["k"]; got != "v2" {
		t.Fatalf("expected refresh to reload children, got %v", got)
	}
}

func TestCombinedPropertiesSource_HasSecretsIfAnyChildHasSecrets(t *testing.T) {
	plain := newMutableSource(domain.PropertiesKind, false, nil)
	secret := newMutableSource(domain.PropertiesKind, true, nil)

	if NewCombinedPropertiesSource([]Source{plain}).HasSecrets() {
		t.Error("expected no secrets when no child has secrets")
	}
	if !NewCombinedPropertiesSource([]Source{plain, secret}).HasSecrets() {
		t.Error("expected secrets when any child has secrets")
	}
}

func TestCombinedPropertiesSource_OnChangedIfAnyChildMatches(t *testing.T) {
	miss := &eventSource{mutableSource: newMutableSource(domain.PropertiesKind, false, nil)}
	hit := &eventSource{mutableSource: newMutableSource(domain.PropertiesKind, false, nil), matches: true}

	if NewCombinedPropertiesSource([]Source{miss}).OnChanged(testEvent{}) {
		t.Error("expected no match when no child matches")
	}
	if !NewCombinedPropertiesSource([]Source{miss, hit}).OnChanged(testEvent{}) {
		t.Error("expected match when any child matches")
	}
}
