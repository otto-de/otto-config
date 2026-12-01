package ottoconfig

import "testing"

func TestGetValueAsString(t *testing.T) {
	c := NewCacheWithProperties(map[string]string{"k": "v"})
	if got, ok := GetValueAsString[string](c, "k"); !ok || got != "v" {
		t.Fatalf("expected (v, true), got (%q, %v)", got, ok)
	}
	if got := GetValueAsStringOr[string](c, "missing", "def"); got != "def" {
		t.Fatalf("expected def, got %q", got)
	}
}

func TestGetValueAsInt(t *testing.T) {
	c := NewCacheWithProperties(map[string]string{"k": "5"})
	if got := GetValueAsInt[string](c, "k", -1); got != 5 {
		t.Fatalf("expected 5, got %d", got)
	}
	if got := GetValueAsInt[string](c, "missing", -1); got != -1 {
		t.Fatalf("expected default -1, got %d", got)
	}
	c2 := NewCacheWithProperties(map[string]string{"k": "not-an-int"})
	if got := GetValueAsInt[string](c2, "k", -1); got != -1 {
		t.Fatalf("expected default -1 for unparsable int, got %d", got)
	}
}

func TestGetValueAsBool(t *testing.T) {
	c := NewCacheWithProperties(map[string]string{"k": "true"})
	if got := GetValueAsBool[string](c, "k", false); !got {
		t.Fatal("expected true")
	}
	if got := GetValueAsBool[string](c, "missing", true); !got {
		t.Fatal("expected default true for missing key")
	}
	if got := GetValueAsBool[string](NewCacheWithProperties(map[string]string{"k": "TrUe"}), "k", false); !got {
		t.Fatal("expected true for case-insensitive \"true\"")
	}
	// Java's Boolean.parseBoolean yields false for any present non-"true"
	// value, so the default must not be applied here.
	for _, value := range []string{"not-a-bool", "1", "yes", "on"} {
		c2 := NewCacheWithProperties(map[string]string{"k": value})
		if got := GetValueAsBool[string](c2, "k", true); got {
			t.Fatalf("expected false for present value %q, got true", value)
		}
	}
}

func TestGetValues(t *testing.T) {
	c := NewCacheWithProperties(map[string]string{
		"list":  " a, b ,,c ,",
		"empty": "",
	})

	got := GetValues[string](c, "list")
	if len(got) != 3 || got[0] != "a" || got[1] != "b" || got[2] != "c" {
		t.Fatalf("expected [a b c], got %v", got)
	}
	if got := GetValues[string](c, "empty"); got == nil || len(got) != 0 {
		t.Fatalf("expected empty non-nil slice for empty value, got %#v", got)
	}
	if got := GetValues[string](c, "missing"); got == nil || len(got) != 0 {
		t.Fatalf("expected empty non-nil slice for missing key, got %#v", got)
	}
}

func TestWithOverrides_GetValueAndContainsKey(t *testing.T) {
	base := NewCacheWithProperties(map[string]string{"a": "base-a", "b": "base-b"})
	c := WithOverrides[string](base, map[string]string{"a": "override-a", "c": "override-c"})

	if got, _ := c.GetValue("a"); got != "override-a" {
		t.Errorf("expected override to win, got %q", got)
	}
	if got, _ := c.GetValue("b"); got != "base-b" {
		t.Errorf("expected fallback to base, got %q", got)
	}
	if !c.ContainsKey("c") || c.ContainsKey("missing") {
		t.Error("ContainsKey must see overrides and still reject unknown keys")
	}
	if got := c.GetValueOr("missing", "def"); got != "def" {
		t.Errorf("expected default, got %q", got)
	}
}

func TestWithOverrides_PropertiesAndIsEmptyIncludeOverrides(t *testing.T) {
	base := NewCacheWithProperties(map[string]string{"a": "base-a", "b": "base-b"})
	c := WithOverrides[string](base, map[string]string{"a": "override-a", "c": "override-c"})

	props := c.Properties()
	if len(props) != 3 || props["a"] != "override-a" || props["b"] != "base-b" || props["c"] != "override-c" {
		t.Fatalf("expected base merged with overrides, got %v", props)
	}
	props["a"] = "mutated"
	if got, _ := c.GetValue("a"); got != "override-a" {
		t.Fatal("Properties() must return a copy")
	}

	if WithOverrides[string](NewCache[string](), map[string]string{"x": "y"}).IsEmpty() {
		t.Error("expected a configuration with only overrides to not be empty")
	}
	if !WithOverrides[string](NewCache[string](), nil).IsEmpty() {
		t.Error("expected no base properties and no overrides to be empty")
	}
}
