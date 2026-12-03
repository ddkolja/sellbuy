package main

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestRunServicesStopsPeerOnError(t *testing.T) {
	stopped := make(chan struct{})
	want := errors.New("listen failed")
	err := runServices(context.Background(), func(context.Context) error {
		return want
	}, func(ctx context.Context) error {
		<-ctx.Done()
		close(stopped)
		return nil
	})
	if !errors.Is(err, want) {
		t.Fatalf("got %v, want wrapped error", err)
	}
	select {
	case <-stopped:
	default:
		t.Fatal("peer was not stopped before return")
	}
}

func TestRunServicesStopsAfterCancellation(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	started := make(chan struct{}, 2)
	service := func(ctx context.Context) error {
		started <- struct{}{}
		<-ctx.Done()
		return nil
	}
	result := make(chan error, 1)
	go func() { result <- runServices(ctx, service, service) }()
	<-started
	<-started
	cancel()
	select {
	case err := <-result:
		if err != nil {
			t.Fatalf("graceful stop returned %v", err)
		}
	case <-time.After(time.Second):
		t.Fatal("services did not stop")
	}
}

func TestRunServicesDetectsUnexpectedStop(t *testing.T) {
	err := runServices(context.Background(), func(context.Context) error { return nil }, func(ctx context.Context) error {
		<-ctx.Done()
		return nil
	})
	if err == nil || !strings.Contains(err.Error(), "stopped unexpectedly") {
		t.Fatalf("unexpected result: %v", err)
	}
}

func TestNewDatabaseFailsWhenUnavailable(t *testing.T) {
	db, err := NewDatabase(context.Background(), "postgres://127.0.0.1:1/sellbuy?sslmode=disable")
	if err == nil {
		db.Close()
		t.Fatal("unavailable database was accepted")
	}
}
