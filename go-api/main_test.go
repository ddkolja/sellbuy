package main

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"net"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestServeHTTPStopsOnCancellation(t *testing.T) {
	listener := &blockingListener{started: make(chan struct{}), closed: make(chan struct{})}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	result := make(chan error, 1)
	go func() {
		result <- serveHTTP(ctx, listener, http.HandlerFunc(func(http.ResponseWriter, *http.Request) {}))
	}()
	<-listener.started
	cancel()
	select {
	case err := <-result:
		if err != nil {
			t.Fatalf("shutdown: %v", err)
		}
	case <-time.After(time.Second):
		t.Fatal("server did not stop")
	}
}

type blockingListener struct {
	started chan struct{}
	closed  chan struct{}
	once    sync.Once
}

func (l *blockingListener) Accept() (net.Conn, error) {
	l.once.Do(func() { close(l.started) })
	<-l.closed
	return nil, net.ErrClosed
}

func (l *blockingListener) Close() error {
	select {
	case <-l.closed:
	default:
		close(l.closed)
	}
	return nil
}

func (l *blockingListener) Addr() net.Addr { return &net.TCPAddr{} }

func TestValidateInitData(t *testing.T) {
	botToken = "test-token"
	values := url.Values{
		"auth_date": {strconv.FormatInt(time.Now().Unix(), 10)},
		"user":      {`{"id":123,"first_name":"Test"}`},
	}
	keys := []string{"auth_date", "user"}
	sort.Strings(keys)
	var lines []string
	for _, key := range keys {
		lines = append(lines, key+"="+values.Get(key))
	}
	secret := hmac.New(sha256.New, []byte("WebAppData"))
	secret.Write([]byte(botToken))
	mac := hmac.New(sha256.New, secret.Sum(nil))
	mac.Write([]byte(strings.Join(lines, "\n")))
	values.Set("hash", hex.EncodeToString(mac.Sum(nil)))
	if id, name := validateInitData(values.Encode()); id != 123 || name != "Test" {
		t.Fatalf("valid Telegram data rejected: %d %q", id, name)
	}
	values.Set("user", `{"id":999,"first_name":"Changed"}`)
	if id, _ := validateInitData(values.Encode()); id != 0 {
		t.Fatal("tampered Telegram data accepted")
	}
}
