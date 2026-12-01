package domain

import (
	"encoding/json"
	"testing"
)

func TestProperties_NewAndValues(t *testing.T) {
	p := NewProperties(map[string]string{"a": "1"})
	if p.IsEmpty() {
		t.Fatal("expected populated Properties to not be empty")
	}
	if p.Kind() != PropertiesKind {
		t.Fatalf("expected Kind()=%q, got %q", PropertiesKind, p.Kind())
	}
	if got := p.Values()["a"]; got != "1" {
		t.Fatalf("expected Values()[\"a\"]=\"1\", got %v", got)
	}
}

func TestProperties_CopiesInputMap(t *testing.T) {
	source := map[string]string{"a": "1"}
	p := NewProperties(source)
	source["a"] = "mutated"

	if p.StringValues()["a"] != "1" {
		t.Fatal("expected NewProperties to copy its input map, not alias it")
	}
}

func TestEmptyProperties(t *testing.T) {
	if !EmptyProperties().IsEmpty() {
		t.Fatal("expected EmptyProperties() to be empty")
	}
}

func TestProperties_UnmarshalJSON_CoercesScalarsToStrings(t *testing.T) {
	var p Properties
	data := []byte(`{"s":"text","port":8080,"ratio":1.50,"on":true,"off":false,"gone":null}`)
	if err := json.Unmarshal(data, &p); err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	want := map[string]string{"s": "text", "port": "8080", "ratio": "1.50", "on": "true", "off": "false"}
	got := p.StringValues()
	if len(got) != len(want) {
		t.Fatalf("expected %v, got %v", want, got)
	}
	for k, v := range want {
		if got[k] != v {
			t.Errorf("%s: expected %q, got %q", k, v, got[k])
		}
	}
}

func TestProperties_UnmarshalJSON_RejectsNestedValues(t *testing.T) {
	for _, data := range []string{`{"a":{"b":"c"}}`, `{"a":["b"]}`, `["a"]`} {
		var p Properties
		if err := json.Unmarshal([]byte(data), &p); err == nil {
			t.Errorf("expected an error for %s", data)
		}
	}
}

func TestProperties_JSONRoundTrip(t *testing.T) {
	data, err := json.Marshal(NewProperties(map[string]string{"a": "1"}))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	var p Properties
	if err := json.Unmarshal(data, &p); err != nil || p.StringValues()["a"] != "1" {
		t.Fatalf("round trip failed: %v, %v", err, p.StringValues())
	}

	empty, err := json.Marshal(&Properties{})
	if err != nil || string(empty) != "{}" {
		t.Fatalf("expected a zero Properties to marshal as {}, got %s (%v)", empty, err)
	}
}
