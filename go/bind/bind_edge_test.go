package bind

import (
	"strings"
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
)

type Tags []string

type tagKind string

func TestBind_DefaultAppliesWhenValueCannotBeConverted(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{
		"port":    "not-a-number",
		"enabled": "maybe",
		"ratio":   "x",
	})

	var target struct {
		Port    int     `config:"port,default=8080"`
		Enabled bool    `config:"enabled,default=true"`
		Ratio   float64 `config:"ratio,default=0.25"`
		Plain   int     `config:"port"`
	}
	target.Plain = 7
	if err := Bind(cfg, &target); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if target.Port != 8080 || !target.Enabled || target.Ratio != 0.25 {
		t.Fatalf("expected defaults for unconvertible values, got %+v", target)
	}
	if target.Plain != 7 {
		t.Fatalf("expected a field without default to keep its value, got %d", target.Plain)
	}
}

func TestBind_ValueOverflowingFieldTypeIsTreatedAsUnconvertible(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{"small": "300", "unsigned": "-1", "ok": "100"})

	var target struct {
		Small    int8  `config:"small,default=5"`
		Unsigned uint8 `config:"unsigned,default=6"`
		OK       int8  `config:"ok"`
	}
	if err := Bind(cfg, &target); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if target.Small != 5 || target.Unsigned != 6 || target.OK != 100 {
		t.Fatalf("expected overflowing values to fall back instead of wrapping, got %+v", target)
	}
}

func TestBind_DefaultValueMayContainCommas(t *testing.T) {
	var target struct {
		Hosts []string `config:"hosts,default=a, b ,c"`
	}
	if err := Bind(ottoconfig.NewCache[string](), &target); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if strings.Join(target.Hosts, "|") != "a|b|c" {
		t.Fatalf("expected [a b c], got %v", target.Hosts)
	}
}

func TestBind_NamedStringAndSliceTypes(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{"kind": "fast", "tags": "x,y", "kinds": "p,q"})

	var target struct {
		Kind  tagKind   `config:"kind"`
		Tags  Tags      `config:"tags"`
		Kinds []tagKind `config:"kinds"`
	}
	if err := Bind(cfg, &target); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if target.Kind != "fast" || len(target.Tags) != 2 || target.Tags[1] != "y" || len(target.Kinds) != 2 || target.Kinds[0] != "p" {
		t.Fatalf("unexpected binding: %+v", target)
	}
}

func TestBind_TaggedNestedStructIsRecursedInto(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{"city": "Hamburg"})

	var target struct {
		Address Nested `config:"address"`
	}
	if err := Bind(cfg, &target); err != nil {
		t.Fatalf("expected a tagged struct field to be bound recursively, got %v", err)
	}
	if target.Address.City != "Hamburg" {
		t.Fatalf("expected Address.City=Hamburg, got %q", target.Address.City)
	}
}

func TestBind_UnsupportedFieldTypeIsAnError(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{"m": "x", "ints": "1,2"})

	var mapField struct {
		M map[string]string `config:"m"`
	}
	if err := Bind(cfg, &mapField); err == nil {
		t.Error("expected an error for a map field")
	}

	var intSlice struct {
		Ints []int `config:"ints"`
	}
	if err := Bind(cfg, &intSlice); err == nil {
		t.Error("expected an error for a non-string slice field")
	}
}

func TestBind_UnexportedFieldsAreSkipped(t *testing.T) {
	cfg := ottoconfig.NewCacheWithProperties(map[string]string{"name": "otto"})

	var target struct {
		name string `config:"name"` //nolint:unused
		Name string `config:"name"`
	}
	if err := Bind(cfg, &target); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if target.Name != "otto" {
		t.Fatalf("expected the exported field to be bound, got %q", target.Name)
	}
}

func TestMustBind_PanicsOnInvalidTarget(t *testing.T) {
	defer func() {
		if recover() == nil {
			t.Fatal("expected MustBind to panic for a non-pointer target")
		}
	}()
	MustBind(ottoconfig.NewCache[string](), Target{})
}

func TestRegister_SameNameKeepsFirstBinderAndDoesNotBindNewTarget(t *testing.T) {
	ctx, err := ottoconfig.NewContext("test-app", ottoconfig.WithProfile("integration-test"))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	ctx.SourceRegistry().Register(newTestPropertiesSource(map[string]string{"name": "otto"}))

	var first, second Target
	b1, err := Register(ctx, "target", &first)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	b2, err := Register(ctx, "target", &second)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if b1 != b2 {
		t.Fatal("expected the existing Binder to be returned")
	}
	if first.Name != "otto" || second.Name != "" {
		t.Fatalf("expected only the first target to be bound, got %q and %q", first.Name, second.Name)
	}
}

func TestRegister_NameHeldByNonBinderIsAnError(t *testing.T) {
	ctx, err := ottoconfig.NewContext("test-app")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	ottoconfig.RegisterRefreshableProperty[string](ctx, "taken")

	var target Target
	if _, err := Register(ctx, "taken", &target); err == nil {
		t.Fatal("expected an error instead of a panic when the name is used by another registry entry")
	}
}

func TestRegister_InvalidTargetIsNotRegistered(t *testing.T) {
	ctx, err := ottoconfig.NewContext("test-app")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if _, err := Register(ctx, "bad", "not-a-pointer"); err == nil {
		t.Fatal("expected an error for an invalid target")
	}
	if ctx.PropertyRegistry().Contains("bad") {
		t.Fatal("expected nothing to be registered for an invalid target")
	}
}
