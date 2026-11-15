package main

import (
	"context"
	"embed"
	"fmt"
	"sort"
	"strings"
)

//go:embed migrations/*.sql
var migrationsFS embed.FS

// RunMigrations выполняет миграции базы данных
func RunMigrations(ctx context.Context) error {
	// Создаём таблицу для отслеживания миграций
	_, err := pool.Exec(ctx, `
		CREATE TABLE IF NOT EXISTS schema_migrations (
			version TEXT PRIMARY KEY,
			applied_at TIMESTAMPTZ DEFAULT NOW()
		)`)
	if err != nil {
		return fmt.Errorf("не удалось создать таблицу миграций: %w", err)
	}

	// Получаем список уже применённых миграций
	rows, err := pool.Query(ctx, "SELECT version FROM schema_migrations ORDER BY version")
	if err != nil {
		return fmt.Errorf("не удалось получить список миграций: %w", err)
	}
	defer rows.Close()

	applied := make(map[string]bool)
	for rows.Next() {
		var version string
		if err := rows.Scan(&version); err != nil {
			return err
		}
		applied[version] = true
	}

	// Читаем файлы миграций
	entries, err := migrationsFS.ReadDir("migrations")
	if err != nil {
		return fmt.Errorf("не удалось прочитать каталог миграций: %w", err)
	}

	// Сортируем по имени файла
	var migrations []string
	for _, entry := range entries {
		if !entry.IsDir() && strings.HasSuffix(entry.Name(), ".sql") {
			migrations = append(migrations, entry.Name())
		}
	}
	sort.Strings(migrations)

	// Применяем новые миграции
	for _, filename := range migrations {
		version := strings.TrimSuffix(filename, ".sql")
		
		if applied[version] {
			continue
		}

		fmt.Printf("📦 Применяю миграцию: %s\n", filename)

		content, err := migrationsFS.ReadFile("migrations/" + filename)
		if err != nil {
			return fmt.Errorf("не удалось прочитать %s: %w", filename, err)
		}

		// Выполняем миграцию
		if _, err := pool.Exec(ctx, string(content)); err != nil {
			return fmt.Errorf("ошибка выполнения миграции %s: %w", filename, err)
		}

		// Отмечаем как применённую
		if _, err := pool.Exec(ctx,
			"INSERT INTO schema_migrations (version) VALUES ($1)", version); err != nil {
			return fmt.Errorf("не удалось сохранить версию %s: %w", version, err)
		}

		fmt.Printf("✓ Миграция %s применена\n", filename)
	}

	return nil
}
