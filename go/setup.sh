#!/bin/bash
set -e

echo "🔧 Настройка базы данных sellbuybot"
echo ""

# Проверяем что PostgreSQL запущен
if ! pg_isready -q; then
    echo "❌ PostgreSQL не запущен"
    echo "Запустите: brew services start postgresql@16"
    exit 1
fi

echo "✓ PostgreSQL запущен"
echo ""

# Создаём базу данных
echo "📦 Создаю базу данных sellbuybot..."
createdb -h 127.0.0.1 sellbuybot 2>/dev/null || echo "База уже существует"

echo "✓ База данных создана"
echo ""

# Запускаем Go приложение для выполнения миграций
echo "🚀 Запускаю миграции..."
cd "$(dirname "$0")"

export DATABASE_URL="postgres://localhost:5432/sellbuybot?sslmode=disable"

if [ ! -f sellbuybot-go ]; then
    echo "Компилирую Go приложение..."
    go build -o sellbuybot-go
fi

./sellbuybot-go

echo ""
echo "✅ Готово!"
