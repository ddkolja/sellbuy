package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestRulesRejectAnotherUserBeforeDatabase(t *testing.T) {
	cases := []struct {
		method, path, body string
	}{
		{http.MethodGet, "/api/rules/43", ""},
		{http.MethodPost, "/api/rules/save", `{"user_id":43,"preset_id":1,"template_id":1}`},
		{http.MethodPost, "/api/rules/toggle", `{"user_id":43,"rule_id":1,"enabled":1}`},
		{http.MethodDelete, "/api/rules/1?user_id=43", ""},
	}
	for _, tc := range cases {
		r := httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.body))
		r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, int64(42)))
		w := httptest.NewRecorder()
		initAPI().ServeHTTP(w, r)
		if w.Code != http.StatusForbidden {
			t.Errorf("%s %s: got %d, want 403", tc.method, tc.path, w.Code)
		}
	}
}
