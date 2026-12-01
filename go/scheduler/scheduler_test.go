package scheduler

import (
	"sync/atomic"
	"testing"
	"time"

	ottoconfig "github.com/otto-de/otto-config/go"
)

type countingRefreshable struct{ refreshes atomic.Int32 }

func (c *countingRefreshable) Refresh() { c.refreshes.Add(1) }

func newContext(t *testing.T, props map[string]string) *ottoconfig.Context {
	t.Helper()
	ctx, err := ottoconfig.NewContext("test-app",
		ottoconfig.WithConfiguration(ottoconfig.NewCacheWithProperties(props)))
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	return ctx
}

func TestEnabled_DefaultsToTrueAndHonoursConfig(t *testing.T) {
	if !Enabled(newContext(t, nil)) {
		t.Error("expected scheduling to be enabled by default")
	}
	if Enabled(newContext(t, map[string]string{EnabledConfigKey: "false"})) {
		t.Error("expected scheduling to be disabled by configuration")
	}
}

func TestStartDefault_NilWhenDisabled(t *testing.T) {
	s := StartDefault(newContext(t, map[string]string{EnabledConfigKey: "false"}))
	if s != nil {
		s.Stop()
		t.Fatal("expected no scheduler when disabled")
	}
	s.Stop() // the documented `defer sched.Stop()` pattern must not panic
}

func TestStartDefault_StartsWhenEnabled(t *testing.T) {
	s := StartDefault(newContext(t, nil))
	if s == nil {
		t.Fatal("expected a running scheduler when enabled")
	}
	s.Stop()
}

func TestScheduler_RefreshesContextPeriodically(t *testing.T) {
	ctx := newContext(t, nil)
	refreshable := &countingRefreshable{}
	ctx.ProviderRegistry().Register(refreshable)

	s := New(ctx, WithRefreshInterval(5*time.Millisecond), WithPollInterval(time.Hour))
	s.Start()
	defer s.Stop()

	deadline := time.Now().Add(5 * time.Second)
	for refreshable.refreshes.Load() < 2 {
		if time.Now().After(deadline) {
			t.Fatalf("expected repeated refreshes, got %d", refreshable.refreshes.Load())
		}
		time.Sleep(time.Millisecond)
	}
}

func TestScheduler_StopHaltsRefreshesAndIsIdempotent(t *testing.T) {
	ctx := newContext(t, nil)
	refreshable := &countingRefreshable{}
	ctx.ProviderRegistry().Register(refreshable)

	s := New(ctx, WithRefreshInterval(time.Millisecond), WithPollInterval(time.Hour))
	s.Start()
	s.Stop()
	s.Stop() // must not panic

	after := refreshable.refreshes.Load()
	time.Sleep(20 * time.Millisecond)
	if got := refreshable.refreshes.Load(); got != after {
		t.Fatalf("expected no refreshes after Stop, got %d more", got-after)
	}
}

func TestScheduler_StopWithoutStart(t *testing.T) {
	New(newContext(t, nil)).Stop()
}

func TestNew_IgnoresNonPositiveIntervals(t *testing.T) {
	s := New(newContext(t, nil), WithRefreshInterval(0), WithPollInterval(-time.Second))
	if s.refreshInterval != DefaultRefreshInterval || s.pollInterval != DefaultPollInterval {
		t.Fatalf("expected defaults to be kept, got %v / %v", s.refreshInterval, s.pollInterval)
	}
	s.Start() // time.NewTicker panics on non-positive intervals
	s.Stop()
}
