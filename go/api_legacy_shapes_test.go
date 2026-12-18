package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestSourceStatus(t *testing.T) {
	now := time.Date(2026, 12, 18, 12, 0, 0, 0, time.UTC)
	fresh, old := now.Add(-3*time.Hour), now.Add(-30*time.Hour)
	cases := []struct {
		last *time.Time
		want string
	}{{nil, "empty"}, {&fresh, "ok"}, {&old, "stale"}}
	for _, c := range cases {
		if got := sourceStatus(c.last, now); got != c.want {
			t.Errorf("sourceStatus=%s want %s", got, c.want)
		}
	}
}

func TestWithExtraFieldsKeepsOriginalAndAdds(t *testing.T) {
	inner := func(w http.ResponseWriter, r *http.Request) { sendOK(w, map[string]interface{}{"a": 1}) }
	h := withExtraFields(inner, func(ctx context.Context, b map[string]interface{}) error { b["b"] = 2; return nil })
	rec := httptest.NewRecorder()
	h(rec, httptest.NewRequest("GET", "/x", nil))
	var got map[string]interface{}
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil || got["a"] != float64(1) || got["b"] != float64(2) {
		t.Fatalf("got %v err %v", got, err)
	}
}

func TestWithExtraFieldsPassesErrorsThrough(t *testing.T) {
	inner := func(w http.ResponseWriter, r *http.Request) { sendError(w, 500, "database error") }
	h := withExtraFields(inner, func(ctx context.Context, b map[string]interface{}) error { b["b"] = 2; return nil })
	rec := httptest.NewRecorder()
	h(rec, httptest.NewRequest("GET", "/x", nil))
	if rec.Code != 500 {
		t.Fatalf("code %d", rec.Code)
	}
}
