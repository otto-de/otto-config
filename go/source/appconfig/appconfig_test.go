package appconfig

import (
	"os"
	"path/filepath"
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/domain"
	"github.com/otto-de/otto-config/go/event"
	"github.com/otto-de/otto-config/go/source/file"
)

func newSource(applicationIdentifier, profile string) *Source {
	return New(applicationIdentifier, profile, nil, domain.PropertiesKind, unmarshalProperties,
		func() ottoconfig.RawConfig { return domain.EmptyProperties() }, true)
}

func TestOnChanged_NativeEventMatchesByNameOrID(t *testing.T) {
	s := newSource("my-app", "properties")

	match := event.AppConfigDeploymentEvent{ApplicationName: "my-app", ConfigProfileName: "properties"}
	if !s.OnChanged(match) {
		t.Error("expected an event for this application and profile to match")
	}
	otherApp := event.AppConfigDeploymentEvent{ApplicationName: "other-app", ConfigProfileName: "properties"}
	if s.OnChanged(otherApp) {
		t.Error("expected an event for another application to not match")
	}
	otherProfile := event.AppConfigDeploymentEvent{ApplicationName: "my-app", ConfigProfileName: "toggles"}
	if s.OnChanged(otherProfile) {
		t.Error("expected an event for another configuration profile to not match")
	}
}

func TestOnChanged_CloudTrailEventWithoutNamesMatchesApplication(t *testing.T) {
	s := newSource("my-app", "properties")

	// CloudTrail events carry only AWS-generated IDs for the application and
	// no application/profile names, so they can't be compared by name.
	evt := event.AppConfigDeploymentEvent{ApplicationID: "abc123", ConfigProfileID: "def456"}
	if !s.OnChanged(evt) {
		t.Error("expected an event without names to match, relying on the EventBridge rule filter")
	}
}

func TestOnChanged_IgnoresOtherEventTypes(t *testing.T) {
	if newSource("my-app", "properties").OnChanged(event.SsmParameterChangeEvent{ParameterName: "/x"}) {
		t.Fatal("expected a non-AppConfig event to never match")
	}
}

func TestSource_PullRefreshEnabledAndKind(t *testing.T) {
	s := New("app", "toggles", nil, domain.TogglesKind, unmarshalToggles,
		func() ottoconfig.RawConfig { return domain.EmptyToggles() }, false)

	if s.PullRefreshEnabled() {
		t.Error("expected pull refresh to be disabled")
	}
	if s.Kind() != domain.TogglesKind {
		t.Errorf("unexpected kind %q", s.Kind())
	}
}

func TestUnmarshalProperties(t *testing.T) {
	rc, err := unmarshalProperties([]byte(`{"properties":{"a":"1","port":8080},"ignored":true}`))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if got := rc.Values(); got["a"] != "1" || got["port"] != "8080" || len(got) != 2 {
		t.Fatalf("unexpected properties: %v", got)
	}

	rc, err = unmarshalProperties([]byte(`{}`))
	if err != nil || !rc.IsEmpty() {
		t.Fatalf("expected an empty result without a properties section, got (%v, %v)", rc, err)
	}

	if _, err := unmarshalProperties([]byte(`not json`)); err == nil {
		t.Fatal("expected an error for invalid JSON")
	}
}

func TestUnmarshalToggles(t *testing.T) {
	rc, err := unmarshalToggles([]byte(`{"a":{"enabled":true},"b":{"enabled":false}}`))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if got := rc.Values(); got["a"] != true || got["b"] != false {
		t.Fatalf("unexpected toggles: %v", got)
	}
}

func TestFactories_FallBackToLocalFileForLocalProfile(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, file.DefaultFileName),
		[]byte(`{"properties":{"myKey":"hello"},"toggles":{"myFeature":{"enabled":true}}}`), 0o600); err != nil {
		t.Fatal(err)
	}
	t.Chdir(dir)

	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("integration-test"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled": "aws.appconfig.properties,aws.appconfig.toggles",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	provider := ottoconfig.NewConfigurationProvider(ctx)
	if got, _ := provider.GetValue("myKey"); got != "hello" {
		t.Errorf("expected property from the local file, got %q", got)
	}
	if got, _ := provider.GetValue("myFeature"); got != "true" {
		t.Errorf("expected toggle from the local file, got %q", got)
	}
}
