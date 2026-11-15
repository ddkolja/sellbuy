package main

import (
	"context"
	"encoding/json"
	
)

// GetRadarSettings получает настройки радара
func GetRadarSettings(ctx context.Context, userID int64) (*RadarSettings, error) {
	var settings RadarSettings
	var categories, excludeCategories, includeBrands, excludeBrands, activePresetIDs, monitorChats, workSchedule []byte

	err := pool.QueryRow(ctx, `
		SELECT user_id, status, show_wtb, show_wts, show_spam, show_ads, show_other, show_ignored,
			categories, exclude_categories, include_brands, exclude_brands, plus_words, minus_words,
			active_preset_ids, monitor_chats, work_schedule, created_at, updated_at
		FROM radar_settings WHERE user_id=$1`, userID,
	).Scan(
		&settings.UserID, &settings.Status, &settings.ShowWtb, &settings.ShowWts,
		&settings.ShowSpam, &settings.ShowAds, &settings.ShowOther, &settings.ShowIgnored,
		&categories, &excludeCategories, &includeBrands, &excludeBrands,
		&settings.PlusWords, &settings.MinusWords,
		&activePresetIDs, &monitorChats, &workSchedule,
		&settings.CreatedAt, &settings.UpdatedAt,
	)

	if err != nil {
		return nil, err
	}

	json.Unmarshal(categories, &settings.Categories)
	json.Unmarshal(excludeCategories, &settings.ExcludeCategories)
	json.Unmarshal(includeBrands, &settings.IncludeBrands)
	json.Unmarshal(excludeBrands, &settings.ExcludeBrands)
	json.Unmarshal(activePresetIDs, &settings.ActivePresetIDs)
	json.Unmarshal(monitorChats, &settings.MonitorChats)
	json.Unmarshal(workSchedule, &settings.WorkSchedule)

	return &settings, nil
}

// SaveRadarSettings сохраняет настройки радара
func SaveRadarSettings(ctx context.Context, settings *RadarSettings) error {
	categories, _ := json.Marshal(settings.Categories)
	excludeCategories, _ := json.Marshal(settings.ExcludeCategories)
	includeBrands, _ := json.Marshal(settings.IncludeBrands)
	excludeBrands, _ := json.Marshal(settings.ExcludeBrands)
	activePresetIDs, _ := json.Marshal(settings.ActivePresetIDs)
	monitorChats, _ := json.Marshal(settings.MonitorChats)
	workSchedule, _ := json.Marshal(settings.WorkSchedule)

	_, err := pool.Exec(ctx, `
		INSERT INTO radar_settings (user_id, status, show_wtb, show_wts, show_spam, show_ads, 
			show_other, show_ignored, categories, exclude_categories, include_brands, exclude_brands,
			plus_words, minus_words, active_preset_ids, monitor_chats, work_schedule)
		VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)
		ON CONFLICT (user_id) DO UPDATE SET
			status=EXCLUDED.status, show_wtb=EXCLUDED.show_wtb, show_wts=EXCLUDED.show_wts,
			show_spam=EXCLUDED.show_spam, show_ads=EXCLUDED.show_ads, show_other=EXCLUDED.show_other,
			show_ignored=EXCLUDED.show_ignored, categories=EXCLUDED.categories,
			exclude_categories=EXCLUDED.exclude_categories, include_brands=EXCLUDED.include_brands,
			exclude_brands=EXCLUDED.exclude_brands, plus_words=EXCLUDED.plus_words,
			minus_words=EXCLUDED.minus_words, active_preset_ids=EXCLUDED.active_preset_ids,
			monitor_chats=EXCLUDED.monitor_chats, work_schedule=EXCLUDED.work_schedule`,
		settings.UserID, settings.Status, settings.ShowWtb, settings.ShowWts,
		settings.ShowSpam, settings.ShowAds, settings.ShowOther, settings.ShowIgnored,
		categories, excludeCategories, includeBrands, excludeBrands,
		settings.PlusWords, settings.MinusWords,
		activePresetIDs, monitorChats, workSchedule,
	)
	return err
}
