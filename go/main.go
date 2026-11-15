package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"os/signal"
	"syscall"
)

func main() {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	// Обработка сигналов завершения
	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)
	go func() {
		<-sigChan
		fmt.Println("\n⏹  Получен сигнал завершения...")
		cancel()
	}()

	fmt.Println("🚀 SellBuyBot Go - Запуск...")

	// Инициализация БД
	if err := InitDB(ctx); err != nil {
		log.Fatalf("Ошибка инициализации БД: %v", err)
	}
	defer CloseDB()

	// Запуск миграций
	if err := RunMigrations(ctx); err != nil {
		log.Fatalf("Ошибка миграций: %v", err)
	}

	// Запуск API сервера
	apiAddr := os.Getenv("API_ADDR")
	if apiAddr == "" {
		apiAddr = ":8080"
	}
	go StartAPI(ctx, apiAddr)

	fmt.Printf("✓ Готов к работе (API на %s)\n", apiAddr)
	fmt.Println("Нажмите Ctrl+C для остановки")

	// Ждём сигнала завершения
	<-ctx.Done()
	fmt.Println("👋 Завершение работы...")
}
