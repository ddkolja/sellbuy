package main

import (
	"context"
)

// GetTemplates получает шаблоны пользователя
func GetTemplates(ctx context.Context, userID int64) ([]Template, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, user_id, name, text, created_at, updated_at
		FROM templates WHERE user_id=$1 ORDER BY id DESC`, userID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var templates []Template
	for rows.Next() {
		var t Template
		if err := rows.Scan(&t.ID, &t.UserID, &t.Name, &t.Text, &t.CreatedAt, &t.UpdatedAt); err != nil {
			return nil, err
		}
		templates = append(templates, t)
	}
	return templates, nil
}

// AddTemplate добавляет шаблон
func AddTemplate(ctx context.Context, t *Template) (int64, error) {
	var id int64
	err := pool.QueryRow(ctx, `
		INSERT INTO templates (user_id, name, text) VALUES ($1, $2, $3) RETURNING id`,
		t.UserID, t.Name, t.Text).Scan(&id)
	return id, err
}

// UpdateTemplate обновляет шаблон
func UpdateTemplate(ctx context.Context, t *Template) error {
	_, err := pool.Exec(ctx, `
		UPDATE templates SET name=$1, text=$2 WHERE id=$3 AND user_id=$4`,
		t.Name, t.Text, t.ID, t.UserID)
	return err
}

// DeleteTemplate удаляет шаблон
func DeleteTemplate(ctx context.Context, userID, templateID int64) error {
	_, err := pool.Exec(ctx, "DELETE FROM templates WHERE id=$1 AND user_id=$2", templateID, userID)
	return err
}

// GetCategories получает все категории
func GetCategories(ctx context.Context) ([]Category, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, parent_id, name, slug, approved, sort_order
		FROM categories WHERE approved=true ORDER BY sort_order`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var categories []Category
	for rows.Next() {
		var c Category
		if err := rows.Scan(&c.ID, &c.ParentID, &c.Name, &c.Slug, &c.Approved, &c.SortOrder); err != nil {
			return nil, err
		}
		categories = append(categories, c)
	}
	return categories, nil
}

// GetBlacklistItems получает чёрный список пользователя
func GetBlacklistItems(ctx context.Context, userID int64) ([]BlacklistItem, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, user_id, blocked_user_id, blocked_username, reason, block_types, created_at
		FROM blacklist WHERE user_id=$1 ORDER BY id DESC`, userID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var items []BlacklistItem
	for rows.Next() {
		var item BlacklistItem
		if err := rows.Scan(&item.ID, &item.UserID, &item.BlockedUserID, &item.BlockedUsername,
			&item.Reason, &item.BlockTypes, &item.CreatedAt); err != nil {
			return nil, err
		}
		items = append(items, item)
	}
	return items, nil
}

// AddBlacklistItem добавляет в чёрный список
func AddBlacklistItem(ctx context.Context, item *BlacklistItem) (int64, error) {
	var id int64
	err := pool.QueryRow(ctx, `
		INSERT INTO blacklist (user_id, blocked_user_id, blocked_username, reason, block_types)
		VALUES ($1, $2, $3, $4, $5) RETURNING id`,
		item.UserID, item.BlockedUserID, item.BlockedUsername, item.Reason, item.BlockTypes).Scan(&id)
	return id, err
}

// DeleteBlacklistItem удаляет из чёрного списка
func DeleteBlacklistItem(ctx context.Context, userID, itemID int64) error {
	_, err := pool.Exec(ctx, "DELETE FROM blacklist WHERE id=$1 AND user_id=$2", itemID, userID)
	return err
}
