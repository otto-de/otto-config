package secretsmanager

import (
	"os"
	"path/filepath"
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/event"
	"github.com/otto-de/otto-config/go/source/file"
)

func TestMergeEntriesAsListValues_GroupsAndJoins(t *testing.T) {
	entries := []entry{
		{key: "user_AWSCURRENT", value: "alice"},
		{key: "user_AWSPREVIOUS", value: "bob"},
		{key: "password_AWSCURRENT", value: "secret1"},
	}

	result := mergeEntriesAsListValues(entries, func(key string) string {
		return versionSuffixPattern.ReplaceAllString(key, "")
	})

	if result["user"] != "alice,bob" {
		t.Fatalf("expected user=\"alice,bob\", got %q", result["user"])
	}
	if result["password"] != "secret1" {
		t.Fatalf("expected password=\"secret1\", got %q", result["password"])
	}
}

func TestMergeEntriesAsListValues_SortsValuesWithinGroup(t *testing.T) {
	entries := []entry{
		{key: "user_AWSPREVIOUS", value: "zebra"},
		{key: "user_AWSCURRENT", value: "alpha"},
	}

	result := mergeEntriesAsListValues(entries, func(key string) string {
		return versionSuffixPattern.ReplaceAllString(key, "")
	})

	// Entries are sorted by (key, value) before grouping, so AWSCURRENT
	// (alphabetically before AWSPREVIOUS) sorts first regardless of input
	// order.
	if result["user"] != "alpha,zebra" {
		t.Fatalf("expected sorted \"alpha,zebra\", got %q", result["user"])
	}
}

func TestSource_OnChanged_MatchesByArnOrName(t *testing.T) {
	s := New(nil, "arn:aws:secretsmanager:eu-central-1:123456789012:secret:otto-config-abcdef", true)

	if !s.OnChanged(event.SecretsManagerChangeEvent{SecretID: "otto-config"}) {
		t.Fatal("expected a bare secret name contained in the full ARN to match")
	}
	if s.OnChanged(event.SecretsManagerChangeEvent{SecretID: "some-unrelated-secret"}) {
		t.Fatal("expected an unrelated secret id to not match")
	}
}

func TestSource_OnChanged_IgnoresOtherEventTypes(t *testing.T) {
	s := New(nil, "otto-config", true)

	if s.OnChanged(event.SsmParameterChangeEvent{ParameterName: "/otto-config/x"}) {
		t.Fatal("expected a non-SecretsManagerChangeEvent to never match")
	}
}

func TestFactory_FallsBackToLocalFileForLocalProfile(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, file.DefaultFileName),
		[]byte(`{"properties":{"db.password":"local-secret"}}`), 0o600); err != nil {
		t.Fatal(err)
	}
	t.Chdir(dir)

	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("test"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled": "aws.secrets",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	provider := ottoconfig.NewConfigurationProvider(ctx)
	if got, _ := provider.GetValue("db.password"); got != "local-secret" {
		t.Fatalf("expected the local properties.json to be served, got %q", got)
	}
}

func TestFactory_RequiresSecretARNOutsideLocalProfiles(t *testing.T) {
	t.Chdir(t.TempDir())

	_, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("production"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled": "aws.secrets",
		})))
	if err == nil {
		t.Fatal("expected an error for the missing otto.config.aws.secrets.arn key")
	}
}
