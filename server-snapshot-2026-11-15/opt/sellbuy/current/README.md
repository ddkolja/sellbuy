# Veranda BY / SellBuy

Один репозиторий на все части системы: приём сообщений, парсер цен, API каталога,
Telegram-боты, панель, витрина, iOS-приложение, выкладка.

Этот репозиторий — **источник правды**. На сервере ничего не правят руками:
изменение идёт путём «коммит → тег → проверка → релиз → откат при необходимости».

## Что где

| Каталог | Что это | Живёт на сервере сейчас |
|---|---|---|
| `bots/sellbuy/` | Telegram-бот SellBuy, userbot-приём сообщений, Web App-панель | `/root/sellbuybot` |
| `bots/price/` | прайс-бот Veranda BY (клиенты, админка, прайсы) | `/root/pricebot` |
| `api/catalog/` | Catalog API для сайта, бота и iOS | `/opt/veranda-api` |
| `api/catalog-go/` | Go-версия каталога (тень) | `/opt/sellbuy-go-catalog` |
| `parser/shadow-go/` | Go-парсер цен (тень, сравнение с Python) | `/opt/sellbuy-go-parser` |
| `web/theme/` | тема WordPress | `/var/www/veranda-wp/wp-content/themes/veranda-theme` |
| `web/shop-ui/` | статическая витрина | `/var/www/veranda-shop-ui` |
| `ios/` | приложение Dieza ScoreOMR/Veranda (Swift) | в App Store, собирается локально |
| `migrations/` | базовые схемы SQLite и PostgreSQL | — |
| `deploy/` | юниты systemd, конфиги nginx, скрипты выкладки и бэкапа | `/etc/systemd/system`, `/etc/nginx` |
| `docs/` | заметки по эксплуатации и состоянию тестов | — |

Каждая часть запускается из своего каталога, как и раньше: импорты внутри
приложения плоские (`from config import …`), поэтому каталог приложения —
это его рабочая директория.

## Проверка

    make check

Собирает весь Python (`compileall`), гоняет отобранные тесты и `go test`/`go vet`.
Отдельно — что происходит со старыми тестами: `docs/TESTS.md`.

## Выкладка

Коротко: `deploy/scripts/deploy.sh <тег>` — проверяет, собирает релиз в
`/opt/sellbuy/releases/<тег>`, переключает `current` и перезапускает только
изменившиеся службы. Откат — `deploy/scripts/rollback.sh` (одна команда,
возвращает `current` на предыдущий релиз). Подробности — `deploy/README.md`.

## Секреты

Ни одного токена в коде и в git. На сервере секреты лежат в
`/etc/sellbuy/sellbuybot.env` и `/etc/sellbuy/pricebot.env` (права 600,
владелец root), службы получают их через `EnvironmentFile`. Ключ Google
(`service_account.json`) — тоже вне репозитория.

## Данные и резервные копии

Базы, фотографии, сессии Telegram и рабочие JSON не входят в репозиторий.
Ежесуточный шифрованный бэкап (restic) — `/var/backups/sellbuy-restic`,
проверка восстановления — `deploy/scripts/sellbuy-restore-drill.sh`.
