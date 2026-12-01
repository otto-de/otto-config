package ottoconfig

import (
	"errors"
	"testing"
)

type fakeClient struct{ name string }

func TestClientRegistry_RegisterAndGetByType(t *testing.T) {
	cr := NewClientRegistry()
	if _, ok := GetClient[*fakeClient](cr); ok {
		t.Fatal("expected no client before registration")
	}

	client := &fakeClient{name: "a"}
	RegisterClient(cr, client)

	got, ok := GetClient[*fakeClient](cr)
	if !ok || got != client {
		t.Fatalf("expected the registered client, got (%v, %v)", got, ok)
	}
	if _, ok := GetClient[fakeClient](cr); ok {
		t.Fatal("clients are keyed by exact type: *fakeClient must not satisfy fakeClient")
	}
}

func TestGetOrRegisterClient_CreatesOnce(t *testing.T) {
	cr := NewClientRegistry()
	calls := 0
	create := func() *fakeClient {
		calls++
		return &fakeClient{}
	}

	first := GetOrRegisterClient(cr, create)
	second := GetOrRegisterClient(cr, create)

	if first != second || calls != 1 {
		t.Fatalf("expected a single shared instance, got %d creations", calls)
	}
}

func TestGetOrRegisterClientErr(t *testing.T) {
	cr := NewClientRegistry()

	boom := errors.New("boom")
	if got, err := GetOrRegisterClientErr(cr, func() (*fakeClient, error) { return &fakeClient{}, boom }); !errors.Is(err, boom) || got != nil {
		t.Fatalf("expected (nil, boom), got (%v, %v)", got, err)
	}
	if _, ok := GetClient[*fakeClient](cr); ok {
		t.Fatal("a failed creation must not be registered")
	}

	created, err := GetOrRegisterClientErr(cr, func() (*fakeClient, error) { return &fakeClient{name: "ok"}, nil })
	if err != nil || created.name != "ok" {
		t.Fatalf("expected successful creation, got (%v, %v)", created, err)
	}
	again, _ := GetOrRegisterClientErr(cr, func() (*fakeClient, error) { return &fakeClient{name: "other"}, nil })
	if again != created {
		t.Fatal("expected the registered client to be reused")
	}
}
