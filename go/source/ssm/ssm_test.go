package ssm

import (
	"os"
	"path/filepath"
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/event"
	"github.com/otto-de/otto-config/go/source/file"
)

func TestAddServiceLevelProperty_MatchingApplication(t *testing.T) {
	s := New("my-app", nil, "/search/develop", true, false)
	properties := map[string]string{}

	s.addServiceLevelProperty(properties, "/search/develop/my-app/config/some-key", "value")

	if properties["some-key"] != "value" {
		t.Fatalf("expected bare alias \"some-key\" for the matching application, got %v", properties)
	}
}

func TestAddServiceLevelProperty_OtherService(t *testing.T) {
	s := New("my-app", nil, "/search/develop", true, false)
	properties := map[string]string{}

	s.addServiceLevelProperty(properties, "/search/develop/other-service/config/some-key", "value")

	if properties["other-service/some-key"] != "value" {
		t.Fatalf("expected \"other-service/some-key\" alias for a different service, got %v", properties)
	}
}

func TestAddServiceLevelProperty_NonLegacyFormat(t *testing.T) {
	s := New("my-app", nil, "/search/develop", true, false)
	properties := map[string]string{}

	s.addServiceLevelProperty(properties, "/search/develop/plain-key", "value")

	if len(properties) != 0 {
		t.Fatalf("expected no alias added for a non-legacy-format key, got %v", properties)
	}
}

func TestAddServiceLevelProperty_NoConfigSegment(t *testing.T) {
	s := New("my-app", nil, "/search/develop", true, false)
	properties := map[string]string{}

	// Same 5-segment shape as the legacy format, but without a literal
	// "/config/" segment, so addServiceLevelProperty should bail out early
	// via its strings.Contains(name, "/config/") guard before ever running
	// the regex.
	s.addServiceLevelProperty(properties, "/search/develop/my-app/other/some-key", "value")

	if len(properties) != 0 {
		t.Fatalf("expected no alias added without a /config/ segment, got %v", properties)
	}
}

func TestSource_OnChanged_MatchesPathPrefix(t *testing.T) {
	s := New("my-app", nil, "/search/develop", true, false)

	if !s.OnChanged(event.SsmParameterChangeEvent{ParameterName: "/search/develop/my-app/key"}) {
		t.Error("expected a parameter under the path prefix to match")
	}
	if s.OnChanged(event.SsmParameterChangeEvent{ParameterName: "/other/develop/key"}) {
		t.Error("expected a parameter outside the path prefix to not match")
	}
	if s.OnChanged(event.SecretsManagerChangeEvent{SecretID: "/search/develop"}) {
		t.Error("expected a non-SSM event to never match")
	}
}

func TestFactory_FallsBackToLocalFileForLocalProfile(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, file.DefaultFileName),
		[]byte(`{"properties":{"myKey":"hello"},"toggles":{"f":{"enabled":true}}}`), 0o600); err != nil {
		t.Fatal(err)
	}
	t.Chdir(dir)

	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("local"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled": "aws.ssm",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	provider := ottoconfig.NewConfigurationProvider(ctx)
	if got, _ := provider.GetValue("myKey"); got != "hello" {
		t.Fatalf("expected the local properties.json to be served, got %q (all: %v)", got, provider.Properties())
	}
}
