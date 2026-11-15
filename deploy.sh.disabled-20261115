#!/bin/bash
# Деплой на прод: sniper (137.74.113.227), /root/sellbuybot
# Использует ssh-алиас "sniper" (~/.ssh/config) и passwordless sudo.
set -e

echo "🚀 Загружаем файлы на сервер..."

rsync -avz \
  --exclude 'venv' --exclude '.venv-mac' --exclude '__pycache__' \
  --exclude '.git' --exclude '.claude' --exclude '.pytest_cache' \
  --exclude 'database.db' --exclude '*.session' --exclude '*.session-journal' \
  --exclude 'backup_db.sql' --exclude '.DS_Store' \
  --exclude 'client_categories.json' \
  --rsync-path="sudo rsync" \
  ./ sniper:/root/sellbuybot/

echo "♻️  Перезапускаем sellbuybot.service..."
ssh sniper "sudo systemctl restart sellbuybot.service && sleep 3 && sudo systemctl is-active sellbuybot.service"

echo "✅ Готово: https://sellbuybot.dieza.net"
