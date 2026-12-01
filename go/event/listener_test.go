package event

import (
	"testing"

	ottoconfig "github.com/otto-de/otto-config/go"
	"github.com/otto-de/otto-config/go/domain"
)

type recordingSource struct {
	*ottoconfig.CachedSource
	matches   bool
	refreshes int
}

func newRecordingSource(matches bool) *recordingSource {
	s := &recordingSource{matches: matches}
	s.CachedSource = ottoconfig.NewCachedSource(
		func() (ottoconfig.RawConfig, error) { return domain.EmptyProperties(), nil },
		func() ottoconfig.RawConfig { return domain.EmptyProperties() })
	return s
}

func (s *recordingSource) Kind() string                          { return domain.PropertiesKind }
func (s *recordingSource) OnChanged(ottoconfig.ChangeEvent) bool { return s.matches }
func (s *recordingSource) Refresh()                              { s.refreshes++ }

func TestListener_DispatchRefreshesOnlyMatchingSources(t *testing.T) {
	ctx, err := ottoconfig.NewContext("app")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	hit, miss := newRecordingSource(true), newRecordingSource(false)
	ctx.SourceRegistry().Register(hit)
	ctx.SourceRegistry().Register(miss)

	NewListener(nil, "queue-url", ctx).dispatch(UnknownChangeEvent{Src: "x", Typ: "y"})

	if hit.refreshes != 1 {
		t.Errorf("expected the matching source to be refreshed once, got %d", hit.refreshes)
	}
	if miss.refreshes != 0 {
		t.Errorf("expected the non-matching source to be left alone, got %d refreshes", miss.refreshes)
	}
}

func TestParse_MalformedDetailIsAnError(t *testing.T) {
	if _, err := Parse([]byte(`{"source":"aws.ssm","detail":"not-an-object"}`)); err == nil {
		t.Fatal("expected an error for a non-object detail")
	}
}

func TestParse_MissingDetailYieldsEmptyFields(t *testing.T) {
	evt, err := Parse([]byte(`{"source":"aws.ssm","detail-type":"Parameter Store Change"}`))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	ssm, ok := evt.(SsmParameterChangeEvent)
	if !ok || ssm.ParameterName != "" || ssm.Operation != "" {
		t.Fatalf("expected an empty SsmParameterChangeEvent, got %#v", evt)
	}
}
