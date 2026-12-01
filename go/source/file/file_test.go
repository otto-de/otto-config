package file

import (
	"testing"
	"testing/fstest"

	ottoconfig "github.com/otto-de/otto-config/go"
)

const sampleFile = `{
  "properties": {"name": "otto", "port": 8080},
  "toggles": {"feature": {"enabled": true}, "other": {"enabled": false}}
}`

func sampleFS() fstest.MapFS {
	return fstest.MapFS{DefaultFileName: {Data: []byte(sampleFile)}}
}

func TestNewProperties_ReadsPropertiesSection(t *testing.T) {
	src := NewProperties(sampleFS(), DefaultFileName, "properties")

	got := src.GetOrLoad(true).Values()
	if got["name"] != "otto" || got["port"] != "8080" {
		t.Fatalf("unexpected properties: %v", got)
	}
	if src.Kind() != "properties" {
		t.Fatalf("unexpected kind %q", src.Kind())
	}
}

func TestNewToggles_ReadsTogglesSection(t *testing.T) {
	src := NewToggles(sampleFS(), DefaultFileName, "toggles")

	got := src.GetOrLoad(true).Values()
	if got["feature"] != true || got["other"] != false {
		t.Fatalf("unexpected toggles: %v", got)
	}
	if src.Kind() != "toggles" {
		t.Fatalf("unexpected kind %q", src.Kind())
	}
}

func TestNewProperties_WholeFileWhenNoSection(t *testing.T) {
	fsys := fstest.MapFS{"flat.json": {Data: []byte(`{"a":"1"}`)}}

	if got := NewProperties(fsys, "flat.json", "").GetOrLoad(true).Values(); got["a"] != "1" {
		t.Fatalf("unexpected properties: %v", got)
	}
}

func TestSource_MissingFileOrSectionIsEmpty(t *testing.T) {
	if !NewProperties(fstest.MapFS{}, DefaultFileName, "properties").GetOrLoad(true).IsEmpty() {
		t.Error("expected an empty result for a missing file")
	}
	if !NewProperties(sampleFS(), DefaultFileName, "absent").GetOrLoad(true).IsEmpty() {
		t.Error("expected an empty result for a missing section")
	}
}

func TestSource_InvalidJSONFallsBackToLastKnownGood(t *testing.T) {
	fsys := sampleFS()
	src := NewProperties(fsys, DefaultFileName, "properties")
	if src.GetOrLoad(true).IsEmpty() {
		t.Fatal("expected the initial load to succeed")
	}

	fsys[DefaultFileName] = &fstest.MapFile{Data: []byte(`{not json`)}
	if got := src.GetOrLoad(true).Values(); got["name"] != "otto" {
		t.Fatalf("expected last-known-good values after a parse error, got %v", got)
	}
}

func TestAvailable(t *testing.T) {
	if !Available(sampleFS(), DefaultFileName) {
		t.Error("expected the file to be available")
	}
	if Available(fstest.MapFS{}, DefaultFileName) {
		t.Error("expected a missing file to be unavailable")
	}
}

func TestShouldFallback(t *testing.T) {
	cases := []struct {
		profile string
		fsys    fstest.MapFS
		want    bool
	}{
		{"local", sampleFS(), true},
		{"Integration-Test", sampleFS(), true},
		{"production", sampleFS(), false},
		{"local", fstest.MapFS{}, false},
	}
	for _, tc := range cases {
		ctx, err := ottoconfig.NewContext("app", ottoconfig.WithProfile(tc.profile))
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if got := ShouldFallback(ctx, tc.fsys, DefaultFileName); got != tc.want {
			t.Errorf("ShouldFallback(profile=%q, file present=%v) = %v, want %v",
				tc.profile, len(tc.fsys) > 0, got, tc.want)
		}
	}
}
