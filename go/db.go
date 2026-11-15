package main

import (
	"context"
	"fmt"
	"os"

	"github.com/jackc/pgx/v5/pgxpool"
)

var pool *pgxpool.Pool

// InitDB инициализирует подключение к PostgreSQL
func InitDB(ctx context.Context) error {
	dbURL := os.Getenv("DATABASE_URL")
	if dbURL == "" {
		dbURL = "postgres://postgres:postgres@localhost:5432/sellbuybot?sslmode=disable"
	}

	var err error
	pool, err = pgxpool.New(ctx, dbURL)
	if err != nil {
		return fmt.Errorf("не удалось подключиться к БД: %w", err)
	}

	// Проверяем подключение
	if err := pool.Ping(ctx); err != nil {
		return fmt.Errorf("не удалось пингануть БД: %w", err)
	}

	fmt.Println("✓ PostgreSQL подключён")
	return nil
}

// CloseDB закрывает подключение к БД
func CloseDB() {
	if pool != nil {
		pool.Close()
	}
}
