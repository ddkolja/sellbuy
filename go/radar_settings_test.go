package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestRadarSettingsInputPreservesAndNormalizes(t *testing.T) {
	current := defaultRadarSettings()
	current.MinusWords = "old"
	var body map[string]json.RawMessage
	if err := json.Unmarshal([]byte(`{
		"user_id":42,"status":"stopped","show_wtb":0,"show_wts":1,
		"categories":[99],"include_categories":[1,2],"active_preset_ids":[7],
		"monitor_chats":["source"],"work_schedule":{"enabled":true}
	}`), &body); err != nil {
		t.Fatal(err)
	}
	got, err := parseRadarSettingsInput(current, body)
	if err != nil {
		t.Fatal(err)
	}
	if got.Status != "stopped" || got.ShowWTB || !got.ShowWTS || got.MinusWords != "old" {
		t.Fatalf("fields were not merged: %+v", got)
	}
	if string(got.Categories) != `[1,2]` || string(got.ActivePresetIDs) != `[7]` ||
		string(got.MonitorChats) != `["source"]` || string(got.WorkSchedule) != `{"enabled":true}` {
		t.Fatalf("JSON fields were not preserved: %+v", got)
	}
}

func TestRadarSettingsInputRejectsInvalidValues(t *testing.T) {
	for _, payload := range []string{
		`{"show_wtb":2}`,
		`{"status":"unknown"}`,
		`{"include_categories":"not an array"}`,
		`{"work_schedule":[]}`,
	} {
		var body map[string]json.RawMessage
		if err := json.Unmarshal([]byte(payload), &body); err != nil {
			t.Fatal(err)
		}
		if _, err := parseRadarSettingsInput(defaultRadarSettings(), body); err == nil {
			t.Fatalf("accepted invalid settings: %s", payload)
		}
	}
}

func TestRadarSettingsJSONUsesArrays(t *testing.T) {
	data, err := json.Marshal(defaultRadarSettings())
	if err != nil {
		t.Fatal(err)
	}
	var got map[string]any
	if err := json.Unmarshal(data, &got); err != nil {
		t.Fatal(err)
	}
	if _, ok := got["categories"].([]any); !ok {
		t.Fatalf("categories is not a JSON array: %s", data)
	}
	if _, ok := got["work_schedule"].(map[string]any); !ok {
		t.Fatalf("work_schedule is not an object: %s", data)
	}
}

func TestRadarSaveRejectsAnotherUserBeforeDatabase(t *testing.T) {
	r := httptest.NewRequest(http.MethodPost, "/api/radar/save", strings.NewReader(`{"user_id":43}`))
	r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, int64(42)))
	w := httptest.NewRecorder()
	handleRadarSave(w, r)
	if w.Code != http.StatusForbidden {
		t.Fatalf("status = %d, want 403", w.Code)
	}
}

func TestRadarPresetRouteRejectsAnotherUserBeforeDatabase(t *testing.T) {
	r := httptest.NewRequest(http.MethodPost, "/api/radar/presets", strings.NewReader(`{"user_id":43,"name":"test"}`))
	r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, int64(42)))
	w := httptest.NewRecorder()
	initAPI().ServeHTTP(w, r)
	if w.Code != http.StatusForbidden {
		t.Fatalf("status = %d, want 403", w.Code)
	}
}
