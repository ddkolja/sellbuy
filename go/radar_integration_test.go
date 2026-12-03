package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

// Run only against a disposable PostgreSQL database with the project schema.
func TestRadarAndRulesPostgres(t *testing.T) {
	url := os.Getenv("TEST_DATABASE_URL")
	if url == "" {
		t.Skip("TEST_DATABASE_URL is not set")
	}
	config, err := pgxpool.ParseConfig(url)
	if err != nil {
		t.Fatal(err)
	}
	if config.ConnConfig.Database != "sellbuy_migration_test" {
		t.Fatal("integration test requires database sellbuy_migration_test")
	}
	pool, err := pgxpool.New(context.Background(), url)
	if err != nil {
		t.Fatal(err)
	}
	defer pool.Close()
	previous := db
	db = &Database{Pool: pool}
	defer func() { db = previous }()
	ctx := context.Background()
	uid := time.Now().UnixNano() / 1000
	defer func() {
		pool.Exec(ctx, `DELETE FROM public.autoreply_rules WHERE user_id=$1`, uid)
		pool.Exec(ctx, `DELETE FROM public.radar_filter_presets WHERE user_id=$1`, uid)
		pool.Exec(ctx, `DELETE FROM public.templates WHERE user_id=$1`, uid)
		pool.Exec(ctx, `DELETE FROM public.radar_settings WHERE user_id=$1`, uid)
		pool.Exec(ctx, `DELETE FROM public.users WHERE user_id=$1`, uid)
	}()

	settingsBody := fmt.Sprintf(`{"user_id":%d,"status":"active","show_wtb":0,"include_categories":[1,2],"work_schedule":{"enabled":true}}`, uid)
	r := httptest.NewRequest(http.MethodPost, "/api/radar/save", strings.NewReader(settingsBody))
	r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, uid))
	w := httptest.NewRecorder()
	handleRadarSave(w, r)
	if w.Code != http.StatusOK {
		t.Fatalf("save radar: %d %s", w.Code, w.Body.String())
	}
	stored, err := loadRadarSettings(ctx, uid)
	var categories []int
	var schedule map[string]any
	_ = json.Unmarshal(stored.Categories, &categories)
	_ = json.Unmarshal(stored.WorkSchedule, &schedule)
	if err != nil || stored.ShowWTB || len(categories) != 2 || categories[0] != 1 || categories[1] != 2 || schedule["enabled"] != true {
		t.Fatalf("stored radar settings: %+v, %v", stored, err)
	}

	presetBody := fmt.Sprintf(`{"user_id":%d,"name":"My filter","show_wtb":0,"include_categories":[1,2]}`, uid)
	r = httptest.NewRequest(http.MethodPost, "/api/radar/presets", strings.NewReader(presetBody))
	r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, uid))
	w = httptest.NewRecorder()
	handleRadarPresetSave(w, r)
	if w.Code != http.StatusOK {
		t.Fatalf("save preset: %d %s", w.Code, w.Body.String())
	}
	var saved struct {
		ID int64 `json:"id"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &saved); err != nil || saved.ID <= 0 {
		t.Fatalf("preset response: %s (%v)", w.Body.String(), err)
	}
	var presetData []byte
	err = pool.QueryRow(ctx, `SELECT data FROM public.radar_filter_presets WHERE id=$1 AND user_id=$2`, saved.ID, uid).Scan(&presetData)
	var preset map[string]any
	decodeErr := json.Unmarshal(presetData, &preset)
	presetCategories, ok := preset["include_categories"].([]any)
	if err != nil || decodeErr != nil || !ok || len(presetCategories) != 2 {
		t.Fatalf("preset data: %s (%v)", presetData, err)
	}

	var templateID int64
	if err := pool.QueryRow(ctx, `INSERT INTO public.templates (user_id,name,text) VALUES ($1,'Reply','Hello') RETURNING id`, uid).Scan(&templateID); err != nil {
		t.Fatal(err)
	}
	ruleBody := fmt.Sprintf(`{"user_id":%d,"preset_id":%d,"template_id":%d}`, uid, saved.ID, templateID)
	r = httptest.NewRequest(http.MethodPost, "/api/rules/save", strings.NewReader(ruleBody))
	r = r.WithContext(context.WithValue(r.Context(), authUserIDKey{}, uid))
	w = httptest.NewRecorder()
	handleRulesSave(w, r)
	if w.Code != http.StatusOK {
		t.Fatalf("save rule: %d %s", w.Code, w.Body.String())
	}
}
