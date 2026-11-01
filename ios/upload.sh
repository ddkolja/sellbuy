#!/bin/bash
# Сборка и отправка в App Store Connect.
#
# Нужен ключ App Store Connect API (.p8): App Store Connect →
# «Пользователи и доступ» → «Интеграции» → ключи команды, роль App Manager.
# Файл AuthKey_XXXXXXXXXX.p8 положить в ~/.appstoreconnect/private_keys/
#
# Запуск:  ./upload.sh <KEY_ID> <ISSUER_ID>
# Номер сборки берётся из времени — каждая отправка получает свой.

set -euo pipefail
cd "$(dirname "$0")"

KEY_ID="${1:?укажите KEY_ID — он в имени файла AuthKey_<KEY_ID>.p8}"
ISSUER_ID="${2:?укажите ISSUER_ID — он на странице ключей}"
BUILD_NUMBER="$(date +%Y%m%d%H%M)"

echo "→ Пересобираю проект"
xcodegen generate

echo "→ Архив, сборка $BUILD_NUMBER"
xcodebuild archive \
  -project VerandaBY.xcodeproj \
  -scheme VerandaBY \
  -configuration Release \
  -destination 'generic/platform=iOS' \
  -archivePath build/VerandaBY.xcarchive \
  -allowProvisioningUpdates \
  -authenticationKeyPath "$HOME/.appstoreconnect/private_keys/AuthKey_$KEY_ID.p8" \
  -authenticationKeyID "$KEY_ID" \
  -authenticationKeyIssuerID "$ISSUER_ID" \
  CURRENT_PROJECT_VERSION="$BUILD_NUMBER"

echo "→ Экспорт и отправка"
xcodebuild -exportArchive \
  -archivePath build/VerandaBY.xcarchive \
  -exportOptionsPlist ExportOptions.plist \
  -exportPath build/export \
  -allowProvisioningUpdates \
  -authenticationKeyPath "$HOME/.appstoreconnect/private_keys/AuthKey_$KEY_ID.p8" \
  -authenticationKeyID "$KEY_ID" \
  -authenticationKeyIssuerID "$ISSUER_ID"

echo "✓ Сборка $BUILD_NUMBER отправлена. Обработка на стороне Apple — 5–30 минут."
