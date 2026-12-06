package main

import (
	"fmt"
	"log"
	"os"
)

// Config — всё из окружения, как в старом боте секреты живут вне кода.
type Config struct {
	BotToken      string
	DatabaseURL   string
	ShopURL       string // веб-витрина (Mini App)
	ManagerURL    string // ссылка «Написать» на менеджера
	ManagerChatID int64  // кому приходят заявки
}

func envInt64(name string, def int64) int64 {
	if v := os.Getenv(name); v != "" {
		var n int64
		if _, err := fmt.Sscanf(v, "%d", &n); err == nil {
			return n
		}
	}
	return def
}

func LoadConfig() *Config {
	cfg := &Config{
		BotToken:      os.Getenv("BOT_TOKEN"),
		DatabaseURL:   os.Getenv("DATABASE_URL"),
		ShopURL:       os.Getenv("SHOP_URL"),
		ManagerURL:    os.Getenv("MANAGER_URL"),
		ManagerChatID: envInt64("MANAGER_CHAT_ID", 297946910),
	}
	if cfg.DatabaseURL == "" {
		cfg.DatabaseURL = "postgres://localhost:5432/sellbuy"
	}
	if cfg.ShopURL == "" {
		cfg.ShopURL = "https://verandaby.shop/shop/"
	}
	if cfg.ManagerURL == "" {
		cfg.ManagerURL = "https://t.me/veranda_by39"
	}
	return cfg
}

func mustToken() string {
	token := os.Getenv("BOT_TOKEN")
	if token == "" {
		log.Fatal("Не задана переменная окружения BOT_TOKEN")
	}
	return token
}
