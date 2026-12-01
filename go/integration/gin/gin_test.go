package ginconfig

import (
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/domain"
	"github.com/otto-de/otto-config/go/endpoint"
)

type source struct{ *ottoconfig.CachedSource }

func (source) Kind() string { return domain.PropertiesKind }

func init() {
	gin.SetMode(gin.TestMode)
	ottoconfig.RegisterSourceFactory("test.gin", func(*ottoconfig.Context) (ottoconfig.Source, error) {
		return source{ottoconfig.NewCachedSource(
			func() (ottoconfig.RawConfig, error) {
				return domain.NewProperties(map[string]string{"greeting": "hello"}), nil
			},
			func() ottoconfig.RawConfig { return domain.EmptyProperties() })}, nil
	})
}

func newContext(t *testing.T) *ottoconfig.Context {
	t.Helper()
	ctx, err := ottoconfig.NewContext("my-app", ottoconfig.WithConfiguration(
		ottoconfig.NewCacheWithProperties(map[string]string{
			"otto.config.sources.enabled":       "test.gin",
			"otto.config.endpoint.configs.apps": "other-app",
			endpoint.EnabledConfigKey:           "true",
		})))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	return ctx
}

func do(r http.Handler, method, path string) *httptest.ResponseRecorder {
	rec := httptest.NewRecorder()
	r.ServeHTTP(rec, httptest.NewRequest(method, path, nil))
	return rec
}

func TestRegisterRoutes_ServesAllFourRoutes(t *testing.T) {
	router := gin.New()
	h, err := RegisterRoutes(router, newContext(t))
	if err != nil || h == nil {
		t.Fatalf("unexpected result: %v, %v", h, err)
	}

	for path, wantBody := range map[string]string{
		"/configs/greeting":           "hello",
		"/my-app/configs/greeting":    "hello",
		"/other-app/configs/greeting": "hello",
		"/configs/unknown":            "",
	} {
		rec := do(router, http.MethodGet, path)
		if rec.Code != http.StatusOK || rec.Body.String() != wantBody {
			t.Errorf("%s: expected 200 %q, got %d %q", path, wantBody, rec.Code, rec.Body.String())
		}
	}
	for _, path := range []string{"/configs", "/my-app/configs"} {
		rec := do(router, http.MethodGet, path)
		if rec.Code != http.StatusOK || rec.Header().Get("Content-Type") != "application/json" {
			t.Errorf("%s: expected a JSON 200, got %d %q", path, rec.Code, rec.Header().Get("Content-Type"))
		}
	}
	if rec := do(router, http.MethodGet, "/unknown-app/configs"); rec.Code != http.StatusNotFound {
		t.Errorf("expected 404 for an unknown app, got %d", rec.Code)
	}
}

func TestRegisterRoutes_OnlyGetIsRouted(t *testing.T) {
	router := gin.New()
	if _, err := RegisterRoutes(router, newContext(t)); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if rec := do(router, http.MethodPost, "/configs"); rec.Code == http.StatusOK {
		t.Fatal("expected POST to not be served")
	}
}

func TestEnabled_ReflectsConfiguration(t *testing.T) {
	if !Enabled(newContext(t)) {
		t.Fatal("expected the endpoint to be enabled")
	}
	ctx, _ := ottoconfig.NewContext("app")
	if Enabled(ctx) {
		t.Fatal("expected the endpoint to be disabled by default")
	}
}
