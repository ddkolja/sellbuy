# SellBuyBot Go

Go-версия бота с PostgreSQL.

## Требования

- Go 1.27+
- PostgreSQL 16+

## Установка PostgreSQL (macOS)

```bash
brew install postgresql@16
brew services start postgresql@16
```

## Создание базы данных

```bash
# Создать базу данных
createdb sellbuybot

# Или через psql
psql postgres
CREATE DATABASE sellbuybot;
\q
```

## Запуск

```bash
cd go
go build -o sellbuybot-go
./sellbuybot-go
```

Переменные окружения:
- `DATABASE_URL` - URL подключения к PostgreSQL (по умолчанию: `postgres://localhost:5432/sellbuybot?sslmode=disable`)

## Структура

```
go/
├── main.go              # Точка входа
├── db.go                # Подключение к БД
├── migrations.go        # Система миграций
├── models.go            # Модели данных
├── users.go             # Работа с пользователями
├── listings.go          # Работа с объявлениями
├── migrations/
│   └── 001_initial.sql  # Начальная схема БД
└── README.md
```

## Миграции

Миграции находятся в `migrations/` и выполняются автоматически при запуске.

Для создания новой миграции:
```bash
# Создать файл миграции
touch migrations/002_add_something.sql
```

## Статус

В разработке. Реализовано:
- ✓ Подключение к PostgreSQL
- ✓ Система миграций
- ✓ Модели данных
- ✓ Работа с пользователями (базовые операции)
- ✓ Работа с объявлениями (базовые операции)

Не реализовано:
- Настройки радара
- Автопостинг
- Автоответы
- Прайс-лист
- Шаблоны
- Чёрный список
- Категории
- Аналитика
- Telegram-бот
- Парсер
- API

## Сравнение с Python-версией

Python-версия (database.py): 1128 строк, SQLite
Go-версия: ~800 строк, PostgreSQL

Преимущества Go:
- Строгая типизация
- Лучшая производительность
- Один бинарник для деплоя
- PostgreSQL вместо SQLite

Преимущества Python (пока):
- Полная функциональность
- Telegram-интеграция
- Парсер
- Веб-панель
