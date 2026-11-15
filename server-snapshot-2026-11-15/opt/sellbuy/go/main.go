package main

import (
	"context"
	"log"
	"os"
	"os/signal"
	"syscall"
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	log.Println("🚀 SellBuyBot Go - Starting...")

	// Загрузка конфигурации
	cfg := LoadConfig()
	if cfg.BotToken == "" {
		log.Fatal("BOT_TOKEN is required")
	}
	if cfg.DatabaseURL == "" {
		log.Fatal("DATABASE_URL is required")
	}

	// Инициализация БД
	var err error
	db, err = NewDatabase(cfg.DatabaseURL)
	if err != nil {
		log.Fatalf("Failed to connect to database: %v", err)
	}
	defer db.Close()
	log.Println("✓ Database connected")

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-sigChan
		log.Println("⏹ Shutting down...")
		cancel()
	}()

	// Запуск WebApp + API сервера (порт 9443)
	webappAddr := os.Getenv("WEBAPP_ADDR")
	if webappAddr == "" {
		webappAddr = ":9443"
	}
	go func() {
		log.Printf("🌐 WebApp+API server on %s", webappAddr)
		if err := StartWebApp(ctx, webappAddr); err != nil && err.Error() != "http: Server closed" {
			log.Fatalf("WebApp server error: %v", err)
		}
	}()

	// Запуск Telegram бота
	bot, err := NewBot(cfg)
	if err != nil {
		log.Fatalf("Failed to create bot: %v", err)
	}

	log.Println("✓ Ready")
	if err := bot.Start(ctx); err != nil {
		log.Fatalf("Bot error: %v", err)
	}
}
