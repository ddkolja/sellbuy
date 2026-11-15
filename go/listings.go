package main

import (
	"context"
	"time"

	"github.com/jackc/pgx/v5"
)

// SaveListing сохраняет объявление
func SaveListing(ctx context.Context, data *Listing) (int64, error) {
	var id int64
	err := pool.QueryRow(ctx, `
		INSERT INTO listings (chat_id, message_id, sender_id, sender_username, msg_type,
			brand, product, model, price, currency, category_id, breadcrumbs, raw_text, is_spam, created_at)
		VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
		RETURNING id`,
		data.ChatID, data.MessageID, data.SenderID, data.SenderUsername, data.MsgType,
		data.Brand, data.Product, data.Model, data.Price, data.Currency, data.CategoryID,
		data.Breadcrumbs, data.RawText, data.IsSpam, time.Now(),
	).Scan(&id)
	return id, err
}

// GetListing получает объявление по ID
func GetListing(ctx context.Context, id int64) (*Listing, error) {
	var listing Listing
	err := pool.QueryRow(ctx, `
		SELECT id, chat_id, message_id, sender_id, sender_username, msg_type,
			brand, product, model, price, currency, category_id, breadcrumbs, 
			raw_text, is_spam, created_at
		FROM listings WHERE id=$1`,
		id,
	).Scan(
		&listing.ID, &listing.ChatID, &listing.MessageID, &listing.SenderID,
		&listing.SenderUsername, &listing.MsgType, &listing.Brand, &listing.Product,
		&listing.Model, &listing.Price, &listing.Currency, &listing.CategoryID,
		&listing.Breadcrumbs, &listing.RawText, &listing.IsSpam, &listing.CreatedAt,
	)

	if err == pgx.ErrNoRows {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &listing, nil
}

// UpdateListingType обновляет тип объявления
func UpdateListingType(ctx context.Context, id int64, newType string) error {
	_, err := pool.Exec(ctx,
		"UPDATE listings SET msg_type=$1 WHERE id=$2",
		newType, id,
	)
	return err
}

// UpdateListingEnrichment обновляет обогащение объявления
func UpdateListingEnrichment(ctx context.Context, id int64, brand, product, model string, msgType *string) error {
	if msgType != nil {
		_, err := pool.Exec(ctx,
			"UPDATE listings SET brand=$1, product=$2, model=$3, msg_type=$4 WHERE id=$5",
			brand, product, model, *msgType, id,
		)
		return err
	}
	_, err := pool.Exec(ctx,
		"UPDATE listings SET brand=$1, product=$2, model=$3 WHERE id=$4",
		brand, product, model, id,
	)
	return err
}

// MarkListingSpam помечает объявление как спам
func MarkListingSpam(ctx context.Context, id int64) error {
	_, err := pool.Exec(ctx,
		"UPDATE listings SET is_spam=true, msg_type='spam' WHERE id=$1",
		id,
	)
	return err
}

// UpdateListingCategory обновляет категорию объявления
func UpdateListingCategory(ctx context.Context, id int64, categoryID int, breadcrumbs string) error {
	_, err := pool.Exec(ctx,
		"UPDATE listings SET category_id=$1, breadcrumbs=$2 WHERE id=$3",
		categoryID, breadcrumbs, id,
	)
	return err
}

// GetStats возвращает статистику по объявлениям за последние 30 дней
func GetStats(ctx context.Context) (map[string]int64, error) {
	since := time.Now().AddDate(0, 0, -30)

	var total, wtb, wts, spam int64

	err := pool.QueryRow(ctx,
		"SELECT COUNT(*) FROM listings WHERE created_at>=$1", since,
	).Scan(&total)
	if err != nil {
		return nil, err
	}

	err = pool.QueryRow(ctx,
		"SELECT COUNT(*) FROM listings WHERE msg_type='wtb' AND created_at>=$1", since,
	).Scan(&wtb)
	if err != nil {
		return nil, err
	}

	err = pool.QueryRow(ctx,
		"SELECT COUNT(*) FROM listings WHERE msg_type='wts' AND created_at>=$1", since,
	).Scan(&wts)
	if err != nil {
		return nil, err
	}

	err = pool.QueryRow(ctx,
		"SELECT COUNT(*) FROM listings WHERE is_spam=true AND created_at>=$1", since,
	).Scan(&spam)
	if err != nil {
		return nil, err
	}

	return map[string]int64{
		"total": total,
		"wtb":   wtb,
		"wts":   wts,
		"spam":  spam,
	}, nil
}

// GetListingsByType получает объявления по типу
func GetListingsByType(ctx context.Context, msgType string, limit int) ([]Listing, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, chat_id, message_id, sender_id, sender_username, msg_type,
			brand, product, model, price, currency, category_id, breadcrumbs, 
			raw_text, is_spam, created_at
		FROM listings 
		WHERE msg_type=$1 
		ORDER BY created_at DESC 
		LIMIT $2`,
		msgType, limit,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var listings []Listing
	for rows.Next() {
		var l Listing
		if err := rows.Scan(
			&l.ID, &l.ChatID, &l.MessageID, &l.SenderID, &l.SenderUsername,
			&l.MsgType, &l.Brand, &l.Product, &l.Model, &l.Price, &l.Currency,
			&l.CategoryID, &l.Breadcrumbs, &l.RawText, &l.IsSpam, &l.CreatedAt,
		); err != nil {
			return nil, err
		}
		listings = append(listings, l)
	}
	return listings, nil
}

// GetRecentListings получает последние объявления
func GetRecentListings(ctx context.Context, limit int) ([]Listing, error) {
	rows, err := pool.Query(ctx, `
		SELECT id, chat_id, message_id, sender_id, sender_username, msg_type,
			brand, product, model, price, currency, category_id, breadcrumbs, 
			raw_text, is_spam, created_at
		FROM listings 
		ORDER BY created_at DESC 
		LIMIT $1`,
		limit,
	)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var listings []Listing
	for rows.Next() {
		var l Listing
		if err := rows.Scan(
			&l.ID, &l.ChatID, &l.MessageID, &l.SenderID, &l.SenderUsername,
			&l.MsgType, &l.Brand, &l.Product, &l.Model, &l.Price, &l.Currency,
			&l.CategoryID, &l.Breadcrumbs, &l.RawText, &l.IsSpam, &l.CreatedAt,
		); err != nil {
			return nil, err
		}
		listings = append(listings, l)
	}
	return listings, nil
}
