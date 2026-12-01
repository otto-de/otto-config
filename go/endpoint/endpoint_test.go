package endpoint

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/domain"
)

type propertiesSource struct {
	*ottoconfig.CachedSource
	hasSecrets bool
}

func newPropertiesSource(hasSecrets bool, values map[string]string) *propertiesSource {
	s := &propertiesSource{hasSecrets: hasSecrets}
	s.CachedSource = ottoconfig.NewCachedSource(
		func() (ottoconfig.RawConfig, error) { return domain.NewProperties(values), nil },
		func() ottoconfig.RawConfig { return domain.EmptyProperties() })
	return s
}

func (s *propertiesSource) Kind() string     { return domain.PropertiesKind }
func (s *propertiesSource) HasSecrets() bool { return s.hasSecrets }

func init() {
	ottoconfig.RegisterSourceFactory("test.endpoint.plain", func(*ottoconfig.Context) (ottoconfig.Source, error) {
		return newPropertiesSource(false, map[string]string{"greeting": "hello", "some_key": "value"}), nil
	})
	ottoconfig.RegisterSourceFactory("test.endpoint.secret", func(*ottoconfig.Context) (ottoconfig.Source, error) {
		return newPropertiesSource(true, map[string]string{"password": "shh"}), nil
	})
}

func newHandler(t *testing.T, extra map[string]string) *Handler {
	t.Helper()
	props := map[string]string{"otto.config.sources.enabled": "test.endpoint.plain,test.endpoint.secret"}
	for k, v := range extra {
		props[k] = v
	}
	ctx, err := ottoconfig.NewContext("my-app",
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(props)))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	h, err := NewHandler(ctx)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	return h
}

func get(h http.Handler, method, path string) *httptest.ResponseRecorder {
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(method, path, nil))
	return rec
}

func TestEnabled_DefaultsToFalse(t *testing.T) {
	ctx, _ := ottoconfig.NewContext("app")
	if Enabled(ctx) {
		t.Error("expected the endpoint to be disabled by default")
	}

	ctx, _ = ottoconfig.NewContext("app", ottoconfig.WithConfiguration(
		ottoconfig.NewCacheWithProperties(map[string]string{EnabledConfigKey: "true"})))
	if !Enabled(ctx) {
		t.Error("expected the endpoint to be enabled by configuration")
	}
}

func TestHandler_ServesAllValuesForOwnAppWithoutSecrets(t *testing.T) {
	rec := get(newHandler(t, nil), http.MethodGet, "/configs")

	if rec.Code != http.StatusOK || rec.Header().Get("Content-Type") != "application/json" {
		t.Fatalf("unexpected response: %d %q", rec.Code, rec.Header().Get("Content-Type"))
	}
	var body map[string]string
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatalf("invalid JSON %q: %v", rec.Body.String(), err)
	}
	if body["greeting"] != "hello" {
		t.Errorf("expected greeting=hello, got %v", body)
	}
	if _, leaked := body["password"]; leaked {
		t.Error("secret-bearing properties must never be exposed")
	}
}

func TestHandler_ServesSingleValueAsPlainText(t *testing.T) {
	h := newHandler(t, nil)

	rec := get(h, http.MethodGet, "/configs/greeting")
	if rec.Code != http.StatusOK || rec.Body.String() != "hello" {
		t.Fatalf("unexpected response: %d %q", rec.Code, rec.Body.String())
	}
	if ct := rec.Header().Get("Content-Type"); ct != "text/plain; charset=utf-8" {
		t.Errorf("unexpected content type %q", ct)
	}

	if rec := get(h, http.MethodGet, "/configs/password"); rec.Body.String() != "" {
		t.Errorf("expected a secret key to resolve to an empty body, got %q", rec.Body.String())
	}
	if rec := get(h, http.MethodGet, "/configs/unknown"); rec.Code != http.StatusOK || rec.Body.String() != "" {
		t.Errorf("expected an unknown key to be a 200 with an empty body, got %d %q", rec.Code, rec.Body.String())
	}
}

func TestHandler_RelaxedBindingAppliesToLookups(t *testing.T) {
	rec := get(newHandler(t, nil), http.MethodGet, "/configs/some-key")
	if rec.Body.String() != "value" {
		t.Fatalf("expected relaxed-binding lookup to find some_key, got %q", rec.Body.String())
	}
}

func TestHandler_AppRoutes(t *testing.T) {
	h := newHandler(t, map[string]string{appsConfigKey: " other-app , my-app,"})

	if rec := get(h, http.MethodGet, "/my-app/configs/greeting"); rec.Body.String() != "hello" {
		t.Errorf("expected own app via /{app}/configs/{key}, got %q", rec.Body.String())
	}
	if rec := get(h, http.MethodGet, "/other-app/configs/greeting"); rec.Body.String() != "hello" {
		t.Errorf("expected configured extra app to be served, got %q", rec.Body.String())
	}
	if rec := get(h, http.MethodGet, "/other-app/configs"); rec.Code != http.StatusOK {
		t.Errorf("expected /{app}/configs to be served, got %d", rec.Code)
	}
	if rec := get(h, http.MethodGet, "/unknown-app/configs"); rec.Code != http.StatusNotFound {
		t.Errorf("expected 404 for an unregistered app, got %d", rec.Code)
	}
	if rec := get(h, http.MethodGet, "/unknown-app/configs/greeting"); rec.Code != http.StatusNotFound {
		t.Errorf("expected 404 for a key of an unregistered app, got %d", rec.Code)
	}
}

func TestHandler_LiteralConfigsSegmentWinsOverAppVariable(t *testing.T) {
	// "/configs/configs" is both "{key}=configs of the own app" and
	// "{app}=configs"; the literal reading must win.
	h := newHandler(t, map[string]string{appsConfigKey: "configs"})

	rec := get(h, http.MethodGet, "/configs/configs")
	if rec.Code != http.StatusOK || rec.Body.String() != "" || rec.Header().Get("Content-Type") != "text/plain; charset=utf-8" {
		t.Fatalf("expected the own-app single-value route, got %d %q", rec.Code, rec.Body.String())
	}
}

func TestHandler_UnknownPathsAre404(t *testing.T) {
	h := newHandler(t, nil)
	for _, path := range []string{"/", "/nope", "/a/b/c/d", "/my-app/nope/key"} {
		if rec := get(h, http.MethodGet, path); rec.Code != http.StatusNotFound {
			t.Errorf("%s: expected 404, got %d", path, rec.Code)
		}
	}
}

func TestHandler_OnlyGetAndHeadAreAllowed(t *testing.T) {
	h := newHandler(t, nil)

	for _, method := range []string{http.MethodPost, http.MethodPut, http.MethodDelete} {
		rec := get(h, method, "/configs")
		if rec.Code != http.StatusMethodNotAllowed || rec.Header().Get("Allow") != "GET, HEAD" {
			t.Errorf("%s: expected 405 with an Allow header, got %d %q", method, rec.Code, rec.Header().Get("Allow"))
		}
	}
	if rec := get(h, http.MethodHead, "/configs"); rec.Code != http.StatusOK {
		t.Errorf("expected HEAD to be served, got %d", rec.Code)
	}
}

func TestHandler_MuxServesTheSameRoutes(t *testing.T) {
	mux := newHandler(t, nil).Mux()

	if rec := get(mux, http.MethodGet, "/configs/greeting"); rec.Body.String() != "hello" {
		t.Errorf("expected the mux to serve the single-value route, got %q", rec.Body.String())
	}
	if rec := get(mux, http.MethodPost, "/configs"); rec.Code != http.StatusMethodNotAllowed {
		t.Errorf("expected the mux to reject POST, got %d", rec.Code)
	}
}

func TestHandler_ProvidersAreRefreshedWithTheContext(t *testing.T) {
	values := map[string]string{"greeting": "v1"}
	ottoconfig.RegisterSourceFactory("test.endpoint.mutable", func(*ottoconfig.Context) (ottoconfig.Source, error) {
		return newMutablePropertiesSource(values), nil
	})
	ctx, err := ottoconfig.NewContext("my-app", ottoconfig.WithConfiguration(
		ottoconfig.NewCacheWithProperties(map[string]string{"otto.config.sources.enabled": "test.endpoint.mutable"})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	h, err := NewHandler(ctx)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if got := get(h, http.MethodGet, "/configs/greeting").Body.String(); got != "v1" {
		t.Fatalf("unexpected initial value %q", got)
	}

	values["greeting"] = "v2"
	ctx.Refresh()

	if got := get(h, http.MethodGet, "/configs/greeting").Body.String(); got != "v2" {
		t.Fatalf("expected Context.Refresh to refresh the endpoint's providers, got %q", got)
	}
}

func newMutablePropertiesSource(values map[string]string) *propertiesSource {
	s := &propertiesSource{}
	s.CachedSource = ottoconfig.NewCachedSource(
		func() (ottoconfig.RawConfig, error) { return domain.NewProperties(values), nil },
		func() ottoconfig.RawConfig { return domain.EmptyProperties() })
	return s
}
