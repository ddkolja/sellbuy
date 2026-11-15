// pricebot-go — покупательский бот Veranda BY (@verandaby_bot).
// Данные только из PostgreSQL: каталог и цены из catalog.*, заказы в sales.*.
package main

import (
	"context"
	"log"
	"os/signal"
	"syscall"

	"github.com/jackc/pgx/v5/pgxpool"
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	cfg := LoadConfig()
	if cfg.BotToken == "" {
		log.Fatal("BOT_TOKEN не задан")
	}

	pool, err := pgxpool.New(context.Background(), cfg.DatabaseURL)
	if err != nil {
		log.Fatalf("база: %v", err)
	}
	defer pool.Close()

	store := NewStore(context.Background(), pool)
	sessions := NewSessions()

	bot, err := NewBot(cfg, store, sessions)
	if err != nil {
		log.Fatal(err)
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	log.Print("pricebot-go запускается")
	if err := bot.Start(ctx); err != nil {
		log.Fatalf("бот: %v", err)
	}
}
