package main

import (
	"context"
	"errors"
	"fmt"
	"log"
	"os"
	"os/signal"
	"syscall"
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	cfg := LoadConfig()
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	if err := run(ctx, cfg); err != nil {
		log.Fatal(err)
	}
}

func run(ctx context.Context, cfg *Config) error {
	if cfg.BotToken == "" {
		return errors.New("BOT_TOKEN is required")
	}
	if cfg.DatabaseURL == "" {
		return errors.New("DATABASE_URL is required")
	}

	var err error
	db, err = NewDatabase(ctx, cfg.DatabaseURL)
	if err != nil {
		return fmt.Errorf("connect to database: %w", err)
	}
	defer db.Close()

	webappAddr := os.Getenv("WEBAPP_ADDR")
	if webappAddr == "" {
		webappAddr = ":9443"
	}
	bot, err := NewBot(cfg)
	if err != nil {
		return fmt.Errorf("create bot: %w", err)
	}
	return runServices(ctx, func(ctx context.Context) error {
		return StartWebApp(ctx, webappAddr)
	}, bot.Start)
}

// runServices waits for both services to stop before the database is closed.
func runServices(ctx context.Context, web, telegram func(context.Context) error) error {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	type result struct {
		name string
		err  error
	}
	results := make(chan result, 2)
	go func() { results <- result{"web", web(ctx)} }()
	go func() { results <- result{"telegram", telegram(ctx)} }()

	var first error
	for i := 0; i < 2; i++ {
		r := <-results
		if first == nil && ctx.Err() == nil {
			if r.err != nil {
				first = fmt.Errorf("%s service: %w", r.name, r.err)
			} else {
				first = fmt.Errorf("%s service stopped unexpectedly", r.name)
			}
		}
		cancel()
	}
	return first
}
