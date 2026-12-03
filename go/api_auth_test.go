package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"net/url"
	"sort"
	"strings"
	"testing"
	"time"
)

func TestTelegramWebUser(t *testing.T) {
	now := time.Unix(1_800_000_000, 0)
	values := url.Values{
		"auth_date": {"1800000000"},
		"user":      {`{"id":297946910,"username":"tester"}`},
		"query_id":  {"test"},
	}
	keys := []string{"auth_date", "query_id", "user"}
	sort.Strings(keys)
	var lines []string
	for _, key := range keys {
		lines = append(lines, key+"="+values.Get(key))
	}
	secret := hmac.New(sha256.New, []byte("WebAppData"))
	secret.Write([]byte("test-token"))
	mac := hmac.New(sha256.New, secret.Sum(nil))
	mac.Write([]byte(strings.Join(lines, "\n")))
	values.Set("hash", hex.EncodeToString(mac.Sum(nil)))
	if id, name, ok := telegramWebUser(values.Encode(), "test-token", now); !ok || id != 297946910 || name != "tester" {
		t.Fatalf("valid initData rejected: %d %q %v", id, name, ok)
	}
	values.Set("user", `{"id":1,"username":"attacker"}`)
	if _, _, ok := telegramWebUser(values.Encode(), "test-token", now); ok {
		t.Fatal("tampered user accepted")
	}
	values.Set("user", `{"id":297946910,"username":"tester"}`)
	if _, _, ok := telegramWebUser(values.Encode(), "test-token", now.Add(25*time.Hour)); ok {
		t.Fatal("expired initData accepted")
	}
}
