#!/bin/bash
# Скрипт для быстрой отправки изменений на сервер

echo "🚀 Загружаем файлы на сервер..."

# Копируем всё содержимое текущей папки, кроме кэша и виртуального окружения
rsync -avz --exclude 'venv' --exclude '__pycache__' --exclude 'database.db' --exclude '*.session' --exclude '*.session-journal' ./ root@209.38.39.174:/root/sellbuybot/

echo "✅ Файлы загружены!"
echo "👉 Теперь открой Telegram и напиши боту команду: /restart"
