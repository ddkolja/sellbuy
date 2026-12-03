package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"

	"github.com/jackc/pgx/v5"
)

type radarSettings struct {
	Status          string          `json:"status"`
	ShowWTB         bool            `json:"show_wtb"`
	ShowWTS         bool            `json:"show_wts"`
	ShowSpam        bool            `json:"show_spam"`
	ShowAds         bool            `json:"show_ads"`
	ShowOther       bool            `json:"show_other"`
	ShowIgnored     bool            `json:"show_ignored"`
	Categories      json.RawMessage `json:"categories"`
	ExcludeCats     json.RawMessage `json:"exclude_categories"`
	IncludeBrands   json.RawMessage `json:"include_brands"`
	ExcludeBrands   json.RawMessage `json:"exclude_brands"`
	PlusWords       string          `json:"plus_words"`
	MinusWords      string          `json:"minus_words"`
	ActivePresetIDs json.RawMessage `json:"active_preset_ids"`
	MonitorChats    json.RawMessage `json:"monitor_chats"`
	WorkSchedule    json.RawMessage `json:"work_schedule"`
}

func defaultRadarSettings() radarSettings {
	return radarSettings{
		Status: "active", ShowWTB: true, ShowWTS: true,
		Categories: json.RawMessage(`[]`), ExcludeCats: json.RawMessage(`[]`),
		IncludeBrands: json.RawMessage(`[]`), ExcludeBrands: json.RawMessage(`[]`),
		ActivePresetIDs: json.RawMessage(`[]`), MonitorChats: json.RawMessage(`[]`),
		WorkSchedule: json.RawMessage(`{}`),
	}
}

func radarBool(raw json.RawMessage) (bool, error) {
	switch string(raw) {
	case "true", "1":
		return true, nil
	case "false", "0":
		return false, nil
	default:
		return false, errors.New("expected boolean or 0/1")
	}
}

func radarJSON(raw json.RawMessage, prefix byte) (json.RawMessage, error) {
	raw = bytes.TrimSpace(raw)
	if len(raw) > 16*1024 || len(raw) == 0 || raw[0] != prefix || !json.Valid(raw) {
		return nil, errors.New("invalid JSON value")
	}
	return append(json.RawMessage(nil), raw...), nil
}

func parseRadarSettingsInput(s radarSettings, body map[string]json.RawMessage) (radarSettings, error) {
	for key, raw := range body {
		switch key {
		case "user_id", "include_services", "exclude_services":
			// These fields are supplied by the existing Mini App; service filters
			// were not stored by the Python implementation either.
		case "status":
			if len(raw) == 0 || raw[0] != '"' {
				return s, fmt.Errorf("invalid %s", key)
			}
			if err := json.Unmarshal(raw, &s.Status); err != nil || (s.Status != "active" && s.Status != "stopped") {
				return s, fmt.Errorf("invalid %s", key)
			}
		case "show_wtb", "show_wts", "show_spam", "show_ads", "show_other", "show_ignored":
			value, err := radarBool(raw)
			if err != nil {
				return s, fmt.Errorf("invalid %s: %w", key, err)
			}
			switch key {
			case "show_wtb":
				s.ShowWTB = value
			case "show_wts":
				s.ShowWTS = value
			case "show_spam":
				s.ShowSpam = value
			case "show_ads":
				s.ShowAds = value
			case "show_other":
				s.ShowOther = value
			case "show_ignored":
				s.ShowIgnored = value
			}
		case "categories", "include_categories", "exclude_categories", "include_brands", "exclude_brands", "active_preset_ids", "monitor_chats":
			if key == "categories" && body["include_categories"] != nil {
				continue
			}
			value, err := radarJSON(raw, '[')
			if err != nil {
				return s, fmt.Errorf("invalid %s: %w", key, err)
			}
			switch key {
			case "categories", "include_categories":
				s.Categories = value
			case "exclude_categories":
				s.ExcludeCats = value
			case "include_brands":
				s.IncludeBrands = value
			case "exclude_brands":
				s.ExcludeBrands = value
			case "active_preset_ids":
				s.ActivePresetIDs = value
			case "monitor_chats":
				s.MonitorChats = value
			}
		case "work_schedule":
			value, err := radarJSON(raw, '{')
			if err != nil {
				return s, fmt.Errorf("invalid %s: %w", key, err)
			}
			s.WorkSchedule = value
		case "plus_words", "minus_words":
			var value string
			if len(raw) == 0 || raw[0] != '"' {
				return s, fmt.Errorf("invalid %s", key)
			}
			if err := json.Unmarshal(raw, &value); err != nil || len(value) > 4096 {
				return s, fmt.Errorf("invalid %s", key)
			}
			if key == "plus_words" {
				s.PlusWords = value
			} else {
				s.MinusWords = value
			}
		}
	}
	return s, nil
}

func loadRadarSettings(ctx context.Context, uid int64) (radarSettings, error) {
	s := defaultRadarSettings()
	err := db.Pool.QueryRow(ctx, `
		SELECT COALESCE(status,'active'), COALESCE(show_wtb,true), COALESCE(show_wts,true),
		       COALESCE(show_spam,false), COALESCE(show_ads,false), COALESCE(show_other,false),
		       COALESCE(show_ignored,false), COALESCE(categories,'[]'::jsonb),
		       COALESCE(exclude_categories,'[]'::jsonb), COALESCE(include_brands,'[]'::jsonb),
		       COALESCE(exclude_brands,'[]'::jsonb), COALESCE(plus_words,''),
		       COALESCE(minus_words,''), COALESCE(active_preset_ids,'[]'::jsonb),
		       COALESCE(monitor_chats,'[]'::jsonb), COALESCE(work_schedule,'{}'::jsonb)
		FROM public.radar_settings WHERE user_id=$1`, uid).Scan(
		&s.Status, &s.ShowWTB, &s.ShowWTS, &s.ShowSpam, &s.ShowAds, &s.ShowOther,
		&s.ShowIgnored, &s.Categories, &s.ExcludeCats, &s.IncludeBrands, &s.ExcludeBrands,
		&s.PlusWords, &s.MinusWords, &s.ActivePresetIDs, &s.MonitorChats, &s.WorkSchedule)
	if errors.Is(err, pgx.ErrNoRows) {
		return defaultRadarSettings(), nil
	}
	return s, err
}

func saveRadarSettings(ctx context.Context, uid int64, s radarSettings) error {
	tx, err := db.Pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	if _, err := tx.Exec(ctx, `INSERT INTO public.users (user_id) VALUES ($1) ON CONFLICT DO NOTHING`, uid); err != nil {
		return err
	}
	_, err = tx.Exec(ctx, `
		INSERT INTO public.radar_settings
		(user_id, status, show_wtb, show_wts, show_spam, show_ads, show_other, show_ignored,
		 categories, exclude_categories, include_brands, exclude_brands, plus_words, minus_words,
		 active_preset_ids, monitor_chats, work_schedule)
		VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10::jsonb,$11::jsonb,$12::jsonb,
		        $13,$14,$15::jsonb,$16::jsonb,$17::jsonb)
		ON CONFLICT (user_id) DO UPDATE SET
		 status=EXCLUDED.status, show_wtb=EXCLUDED.show_wtb, show_wts=EXCLUDED.show_wts,
		 show_spam=EXCLUDED.show_spam, show_ads=EXCLUDED.show_ads, show_other=EXCLUDED.show_other,
		 show_ignored=EXCLUDED.show_ignored, categories=EXCLUDED.categories,
		 exclude_categories=EXCLUDED.exclude_categories, include_brands=EXCLUDED.include_brands,
		 exclude_brands=EXCLUDED.exclude_brands, plus_words=EXCLUDED.plus_words,
		 minus_words=EXCLUDED.minus_words, active_preset_ids=EXCLUDED.active_preset_ids,
		 monitor_chats=EXCLUDED.monitor_chats, work_schedule=EXCLUDED.work_schedule,
		 updated_at=now()`,
		uid, s.Status, s.ShowWTB, s.ShowWTS, s.ShowSpam, s.ShowAds, s.ShowOther, s.ShowIgnored,
		string(s.Categories), string(s.ExcludeCats), string(s.IncludeBrands), string(s.ExcludeBrands),
		s.PlusWords, s.MinusWords, string(s.ActivePresetIDs), string(s.MonitorChats),
		string(s.WorkSchedule))
	if err != nil {
		return err
	}
	return tx.Commit(ctx)
}

func decodeRadarBody(w http.ResponseWriter, r *http.Request) (map[string]json.RawMessage, error) {
	var body map[string]json.RawMessage
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 64*1024)).Decode(&body); err != nil {
		return nil, err
	}
	if body == nil {
		return nil, errors.New("expected object")
	}
	return body, nil
}

func radarUserID(body map[string]json.RawMessage) (int64, error) {
	var uid int64
	if err := json.Unmarshal(body["user_id"], &uid); err != nil || uid <= 0 {
		return 0, errors.New("invalid user_id")
	}
	return uid, nil
}
