package vault

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"

	vaultapi "github.com/hashicorp/vault/api"
	vaultapprole "github.com/hashicorp/vault/api/auth/approle"

	ottoconfig "github.com/otto-de/otto-config/go"
)

// fakeVault serves a KV v2 secret with several versions and enforces a
// token, mimicking Vault answering 403 once a token has expired.
type fakeVault struct {
	mu            sync.Mutex
	validToken    string
	loginToken    string
	loginRequests int
	metadataReads int
	versions      map[string]map[string]string // version -> data
	deleted       map[string]bool
	current       string
}

func newFakeVault() *fakeVault {
	return &fakeVault{
		validToken: "good",
		loginToken: "good",
		current:    "4",
		versions: map[string]map[string]string{
			"1": {"k": "v1"},
			"2": {"k": "v2"},
			"3": {"k": "v3"},
			"4": {"k": "v4"},
		},
		deleted: map[string]bool{"2": true},
	}
}

func (f *fakeVault) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	defer f.mu.Unlock()

	if r.URL.Path == "/v1/auth/approle/login" {
		f.loginRequests++
		f.validToken = f.loginToken
		writeJSON(w, map[string]any{"auth": map[string]any{"client_token": f.loginToken, "lease_duration": 3600}})
		return
	}
	if r.Header.Get("X-Vault-Token") != f.validToken {
		w.WriteHeader(http.StatusForbidden)
		writeJSON(w, map[string]any{"errors": []string{"permission denied"}})
		return
	}

	switch {
	case strings.HasPrefix(r.URL.Path, "/v1/secret/metadata/"):
		f.metadataReads++
		versions := map[string]any{}
		for v := range f.versions {
			deletionTime := ""
			if f.deleted[v] {
				deletionTime = "2024-01-01T00:00:00Z"
			}
			versions[v] = map[string]any{"deletion_time": deletionTime}
		}
		writeJSON(w, map[string]any{"data": map[string]any{"versions": versions}})
	case r.URL.Path == "/v1/secret/data/app":
		version := r.URL.Query().Get("version")
		if version == "" {
			version = f.current
		}
		data, ok := f.versions[version]
		if !ok {
			w.WriteHeader(http.StatusNotFound)
			return
		}
		writeJSON(w, map[string]any{"data": map[string]any{"data": data}})
	default:
		w.WriteHeader(http.StatusNotFound)
	}
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(v)
}

func newClient(t *testing.T, address, token string) *vaultapi.Client {
	t.Helper()
	cfg := vaultapi.DefaultConfig()
	cfg.Address = address
	cfg.MaxRetries = 0
	client, err := vaultapi.NewClient(cfg)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	client.SetToken(token)
	return client
}

func startFakeVault(t *testing.T) (*fakeVault, *httptest.Server) {
	t.Helper()
	fake := newFakeVault()
	server := httptest.NewServer(fake)
	t.Cleanup(server.Close)
	return fake, server
}

func loadK(t *testing.T, s *Source) string {
	t.Helper()
	return s.GetOrLoad(true).Values()["k"].(string)
}

func TestSource_MergesPreviousVersionsSkippingDeletedOnes(t *testing.T) {
	_, server := startFakeVault(t)

	// Versions 4 (current), 3 and 1 are readable; 2 is deleted.
	if got := loadK(t, New(newClient(t, server.URL, "good"), "secret/data/app", 1)); got != "v4,v3" {
		t.Errorf("with 1 previous version: expected \"v4,v3\", got %q", got)
	}
	if got := loadK(t, New(newClient(t, server.URL, "good"), "secret/data/app", 5)); got != "v4,v3,v1" {
		t.Errorf("with 5 previous versions: expected \"v4,v3,v1\", got %q", got)
	}
}

func TestSource_NonPositivePreviousVersionsOnlyReadsCurrent(t *testing.T) {
	for _, previous := range []int{0, -1} {
		fake, server := startFakeVault(t)

		if got := loadK(t, New(newClient(t, server.URL, "good"), "secret/data/app", previous)); got != "v4" {
			t.Errorf("previousVersions=%d: expected \"v4\", got %q", previous, got)
		}
		if fake.metadataReads != 0 {
			t.Errorf("previousVersions=%d: expected no metadata read, got %d", previous, fake.metadataReads)
		}
	}
}

func TestSource_UnknownPathYieldsEmpty(t *testing.T) {
	_, server := startFakeVault(t)

	s := New(newClient(t, server.URL, "good"), "secret/data/missing", 1)
	if !s.GetOrLoad(true).IsEmpty() {
		t.Fatal("expected an empty result for a secret that doesn't exist")
	}
}

func TestSource_ForbiddenWithoutReauthenticationIsAnError(t *testing.T) {
	_, server := startFakeVault(t)

	s := New(newClient(t, server.URL, "expired"), "secret/data/app", 1)
	if _, err := s.Load(); err == nil {
		t.Fatal("expected an error for a rejected token")
	}
}

func TestSource_ReauthenticatesOnceWhenTokenIsRejected(t *testing.T) {
	fake, server := startFakeVault(t)
	client := newClient(t, server.URL, "expired")

	calls := 0
	s := New(client, "secret/data/app", 1).WithReauthentication(func(context.Context) error {
		calls++
		client.SetToken("good")
		return nil
	})

	if got := loadK(t, s); got != "v4,v3" {
		t.Fatalf("expected the read to succeed after re-authentication, got %q", got)
	}
	if calls != 1 {
		t.Fatalf("expected a single re-authentication, got %d", calls)
	}
	if fake.metadataReads != 1 {
		t.Fatalf("expected the re-authenticated client to be reused, got %d metadata reads", fake.metadataReads)
	}
}

func TestSource_ReauthenticationFailureIsReportedWithoutRetryLoop(t *testing.T) {
	_, server := startFakeVault(t)

	calls := 0
	s := New(newClient(t, server.URL, "expired"), "secret/data/app", 1).
		WithReauthentication(func(context.Context) error {
			calls++
			return errors.New("login denied")
		})

	_, err := s.Load()
	if err == nil || !strings.Contains(err.Error(), "login denied") {
		t.Fatalf("expected the login failure to be reported, got %v", err)
	}
	if calls != 1 {
		t.Fatalf("expected exactly one re-authentication attempt, got %d", calls)
	}
}

func TestSource_StillForbiddenAfterReauthenticationFails(t *testing.T) {
	_, server := startFakeVault(t)

	calls := 0
	s := New(newClient(t, server.URL, "expired"), "secret/data/app", 1).
		WithReauthentication(func(context.Context) error {
			calls++
			return nil // login "succeeds" but the token is still rejected
		})

	if _, err := s.Load(); err == nil {
		t.Fatal("expected an error when the retried read is still rejected")
	}
	if calls != 1 {
		t.Fatalf("expected the read to be retried only once, got %d re-authentications", calls)
	}
}

func TestReauthenticator_LogsInWithAppRoleAndInstallsToken(t *testing.T) {
	fake, server := startFakeVault(t)
	fake.validToken = "something-else"
	fake.loginToken = "fresh"

	client := newClient(t, server.URL, "expired")
	method, err := vaultapprole.NewAppRoleAuth("role-id", &vaultapprole.SecretID{FromString: "secret-id"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	reauth := &reauthenticator{client: client, method: method}

	if err := reauth.login(context.Background()); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if client.Token() != "fresh" {
		t.Fatalf("expected the new token to be installed, got %q", client.Token())
	}
	if fake.loginRequests != 1 {
		t.Fatalf("expected one login request, got %d", fake.loginRequests)
	}
}

func TestFactory_LogsInWithAppRoleReadsSecretsAndReauthenticates(t *testing.T) {
	fake, server := startFakeVault(t)
	t.Chdir(t.TempDir())

	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("production"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled":                        "hashicorp.vault",
			"otto.config.hashicorp.vault.url":                    server.URL,
			"otto.config.hashicorp.vault.path":                   " secret/data/app , ",
			"otto.config.hashicorp.vault.auth.approle.role.id":   "role-id",
			"otto.config.hashicorp.vault.auth.approle.secret.id": "secret-id",
			"otto.config.hashicorp.vault.prev.versions":          "1",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if fake.loginRequests != 1 {
		t.Fatalf("expected one login while creating the source, got %d", fake.loginRequests)
	}

	provider := ottoconfig.NewConfigurationProvider(ctx)
	if got, _ := provider.GetValue("k"); got != "v4,v3" {
		t.Fatalf("expected the current and previous secret versions, got %q", got)
	}

	// Simulate token expiry: the server now rejects the client's token until
	// it logs in again.
	fake.mu.Lock()
	fake.validToken = "expired-on-server"
	fake.loginToken = "renewed"
	fake.mu.Unlock()

	provider.Refresh()
	if got, _ := provider.GetValue("k"); got != "v4,v3" {
		t.Fatalf("expected the source to re-login and keep working, got %q", got)
	}
	if fake.loginRequests < 2 {
		t.Fatalf("expected a re-login after the token was rejected, got %d logins", fake.loginRequests)
	}
}

func TestFactory_RequiresPathAndCredentials(t *testing.T) {
	t.Chdir(t.TempDir())

	cases := map[string]map[string]string{
		"missing path": {
			"otto.config.sources.enabled": "hashicorp.vault",
		},
		"missing url": {
			"otto.config.sources.enabled":      "hashicorp.vault",
			"otto.config.hashicorp.vault.path": "secret/data/app",
		},
		"missing approle credentials": {
			"otto.config.sources.enabled":      "hashicorp.vault",
			"otto.config.hashicorp.vault.path": "secret/data/app",
			"otto.config.hashicorp.vault.url":  "http://127.0.0.1:1",
		},
	}
	for name, props := range cases {
		_, err := ottoconfig.NewContext("my-app",
			ottoconfig.WithProfile("production"),
			ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(props)))
		if err == nil {
			t.Errorf("%s: expected an error", name)
		}
	}
}

func TestFactory_FallsBackToLocalFileForLocalProfile(t *testing.T) {
	dir := t.TempDir()
	writeLocalFile(t, dir, `{"properties":{"vault.secret":"local"}}`)
	t.Chdir(dir)

	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithProfile("local"),
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled": "hashicorp.vault",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if got, _ := ottoconfig.NewConfigurationProvider(ctx).GetValue("vault.secret"); got != "local" {
		t.Fatalf("expected the local properties.json to be served, got %q", got)
	}
}

func TestSecretDataStrings(t *testing.T) {
	if secretDataStrings(nil) != nil {
		t.Error("expected nil for a nil secret")
	}
	if secretDataStrings(&vaultapi.Secret{Data: map[string]any{"metadata": 1}}) != nil {
		t.Error("expected nil when the secret has no KV v2 data")
	}

	got := secretDataStrings(&vaultapi.Secret{Data: map[string]any{
		"data": map[string]any{"s": "text", "n": json.Number("42"), "b": true},
	}})
	if got["s"] != "text" || got["n"] != "42" || got["b"] != "true" {
		t.Fatalf("expected values stringified, got %v", got)
	}
}

func writeLocalFile(t *testing.T, dir, content string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(dir, "properties.json"), []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
}
