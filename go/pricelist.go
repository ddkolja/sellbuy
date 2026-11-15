package main

import (
	"context"
	
)

// GetPricelistItems получает прайс-лист пользователя
func GetPricelistItems(ctx context.Context, userID int64) ([]PricelistItem, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, user_id, brand, product, model, price, currency, description, category_id, created_at, updated_at
		FROM pricelist WHERE user_id=$1 ORDER BY id DESC`, userID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var items []PricelistItem
	for rows.Next() {
		var item PricelistItem
		if err := rows.Scan(&item.ID, &item.UserID, &item.Brand, &item.Product, &item.Model,
			&item.Price, &item.Currency, &item.Description, &item.CategoryID,
			&item.CreatedAt, &item.UpdatedAt); err != nil {
			return nil, err
		}
		items = append(items, item)
	}
	return items, nil
}

// AddPricelistItem добавляет элемент в прайс-лист
func AddPricelistItem(ctx context.Context, item *PricelistItem) (int64, error) {
	var id int64
	err := pool.QueryRow(ctx, `
		INSERT INTO pricelist (user_id, brand, product, model, price, currency, description, category_id)
		VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING id`,
		item.UserID, item.Brand, item.Product, item.Model, item.Price, item.Currency, item.Description, item.CategoryID,
	).Scan(&id)
	return id, err
}

// UpdatePricelistItem обновляет элемент прайс-листа
func UpdatePricelistItem(ctx context.Context, item *PricelistItem) error {
	_, err := pool.Exec(ctx, `
		UPDATE pricelist SET brand=$1, product=$2, model=$3, price=$4, currency=$5,
			description=$6, category_id=$7 WHERE id=$8 AND user_id=$9`,
		item.Brand, item.Product, item.Model, item.Price, item.Currency,
		item.Description, item.CategoryID, item.ID, item.UserID)
	return err
}

// DeletePricelistItem удаляет элемент прайс-листа
func DeletePricelistItem(ctx context.Context, userID, itemID int64) error {
	_, err := pool.Exec(ctx, "DELETE FROM pricelist WHERE id=$1 AND user_id=$2", itemID, userID)
	return err
}

// UpsertPricelistItems полностью синхронизирует прайс-лист
func UpsertPricelistItems(ctx context.Context, userID int64, items []PricelistItem) error {
	tx, err := pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)

	// Удаляем старые записи
	if _, err := tx.Exec(ctx, "DELETE FROM pricelist WHERE user_id=$1", userID); err != nil {
		return err
	}

	// Вставляем новые
	for _, item := range items {
		if _, err := tx.Exec(ctx, `
			INSERT INTO pricelist (user_id, brand, product, model, price, currency, description, category_id)
			VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
			userID, item.Brand, item.Product, item.Model, item.Price, item.Currency, item.Description, item.CategoryID); err != nil {
			return err
		}
	}

	return tx.Commit(ctx)
}
