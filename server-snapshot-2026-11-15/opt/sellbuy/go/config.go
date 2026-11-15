package main

import (
	"os"
)

type Config struct {
	BotToken    string
	DatabaseURL string
	APIAddr     string
}

func LoadConfig() *Config {
	return &Config{
		BotToken:    os.Getenv("BOT_TOKEN"),
		DatabaseURL: os.Getenv("DATABASE_URL"),
		APIAddr:     os.Getenv("API_ADDR"),
	}
}
