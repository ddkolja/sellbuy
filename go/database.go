package main

import (
	"context"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

// Global database instance
var db *Database

type Database struct {
	Pool *pgxpool.Pool
}

func NewDatabase(ctx context.Context, dbURL string) (*Database, error) {
	config, err := pgxpool.ParseConfig(dbURL)
	if err != nil {
		return nil, err
	}

	pool, err := pgxpool.NewWithConfig(ctx, config)
	if err != nil {
		return nil, err
	}
	pingCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	if err := pool.Ping(pingCtx); err != nil {
		pool.Close()
		return nil, err
	}

	return &Database{Pool: pool}, nil
}

func (d *Database) Close() {
	if d.Pool != nil {
		d.Pool.Close()
	}
}

func GetStats(ctx context.Context) (map[string]int, error) {
	stats := make(map[string]int)

	rows, err := db.Pool.Query(ctx, `
		SELECT msg_type, COUNT(*) as count 
		FROM listings 
		WHERE created_at > NOW() - INTERVAL '30 days'
		GROUP BY msg_type
	`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	for rows.Next() {
		var msgType string
		var count int
		if err := rows.Scan(&msgType, &count); err != nil {
			return nil, err
		}
		stats[msgType] = count
		stats["total"] += count
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}

	if _, ok := stats["wtb"]; !ok {
		stats["wtb"] = 0
	}
	if _, ok := stats["wts"]; !ok {
		stats["wts"] = 0
	}
	if _, ok := stats["spam"]; !ok {
		stats["spam"] = 0
	}

	return stats, nil
}

type Listing struct {
	ID        int64
	MsgType   string
	RawText   string
	CreatedAt time.Time
}

func GetRecentListings(ctx context.Context, limit int) ([]Listing, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT id, msg_type, raw_text, created_at 
		FROM listings 
		ORDER BY created_at DESC 
		LIMIT $1
	`, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var listings []Listing
	for rows.Next() {
		var l Listing
		if err := rows.Scan(&l.ID, &l.MsgType, &l.RawText, &l.CreatedAt); err != nil {
			return nil, err
		}
		listings = append(listings, l)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return listings, nil
}

type PricelistItem struct {
	ID       int64
	Brand    string
	Product  string
	Price    float64
	Currency string
}

func GetPricelistItems(ctx context.Context, userID int64, limit int) ([]PricelistItem, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT id, brand, product, price, currency 
		FROM pricelist 
		WHERE user_id = $1
		ORDER BY updated_at DESC
		LIMIT $2
	`, userID, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var items []PricelistItem
	for rows.Next() {
		var item PricelistItem
		if err := rows.Scan(&item.ID, &item.Brand, &item.Product, &item.Price, &item.Currency); err != nil {
			return nil, err
		}
		items = append(items, item)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return items, nil
}

type Category struct {
	ID   int64
	Name string
	Slug string
}

func GetCategories(ctx context.Context) ([]Category, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT id, name, slug 
		FROM categories 
		ORDER BY sort_order
	`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var cats []Category
	for rows.Next() {
		var cat Category
		if err := rows.Scan(&cat.ID, &cat.Name, &cat.Slug); err != nil {
			return nil, err
		}
		cats = append(cats, cat)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return cats, nil
}
