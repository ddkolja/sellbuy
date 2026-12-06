# Исправление SellBuy 2026-09-09

Изменения:
- Источник времени цены — дата сообщения или правки поставщика (с часовым поясом).
- Свежесть определяется текущим календарным днём Москвы, без отсечения утренних прайсов до 10:00.
- Старые записи без часового пояса не считаются подтверждением сегодняшней цены: они обновятся при повторном разборе актуальных сообщений.
- Более старое предложение не перезаписывает более новое при последовательном обходе истории.
- Хеш повторного чтения включает дату правки: одинаковый текст с новой правкой обрабатывается заново.
- Резервная Telethon-сессия обрабатывает файлы XLSX.
- Неактивные ссылки прайсов пропускаются.
- Перед повторной авторизацией отсоединяется фоновый клиент, работающий с тем же файлом сессии; до конца сохранения сессии фоновое подключение заблокировано.
- После переподключения повторно загружается кэш диалогов.

Проверки: 7 тестов на серверном Python, включая контроль дат, последовательности цен и отключения клиента перед входом; компиляция пяти изменённых файлов.

Ни цены сайта, ни правила наценки бота этим патчем не изменены. Установка не восстанавливает недействительную авторизацию Telegram: требуется вход владельца.

Установлено на сервер 2026-09-09. Резервная копия кода и SQLite: `/root/sellbuybot-backups/price-fix-20260909T113915Z`.
После установки sellbuybot.service и pricebot.service имеют состояние active/running. Авторизация и доступ к отдельным источникам проверяются отдельно: успешный запуск процесса не означает восстановление всех чатов.

Исправление кнопки меню: обработчик `go_back_legacy` принимает и «Меню», и «🔙 Меню». Проверены фильтр обоих сообщений, сброс FSM и возврат главной клавиатуры; посторонняя кнопка не перехватывается. Тест выполнен без отправки Telegram-сообщений.

Ручное обновление: выбор сессии владельца проверяет живое подключение вместо существования файла. Успешное чтение главным аккаунтом сбрасывает старую ошибку источника. Если все источники не прочитаны, ручное обновление не запускает экспорт и не показывает сообщение об успехе. Частичный результат явно обозначается. Проверено двумя регрессионными сценариями на временной базе.

Общий процесс: при запуске main.py как скрипта регистрируется псевдоним sys.modules['main'] для __main__. Веб-обработчики с `import main` теперь используют те же клиенты и состояния авторизации, а не создают второй экземпляр модуля. Проверка идентичности объектов модулей прошла.

Порядок аккаунтов по указанию владельца: veranda_by39, затем аккаунты из ADMIN_IDS. Для вспомогательных сессий проверяется фактический me.id, а не имя файла. Основной Pyrogram-аккаунт включён через адаптер и используется как резервный, если входит в разрешённый список. Ручное обновление всех/одного источника, плановый обход и чтение привязанных сообщений используют общий пул. Посторонние аккаунты исключены. Автоматическое вступление при разрешении имени источника убрано. Подготовлены 4 теста выбора и адаптера.


## 2026-09-10: truthful session status and identity verification

Read-only Telegram audit: user 5740007734 (veranda_by39) unauthorized; user 6335862685 is correctly ddtradepro, not a swapped Veranda session. Earlier statement about swapped sessions was incorrect. Removed database-lock-as-authorized behavior, reuse live helper for status, verify actual Telegram ID on status and all auth completion paths. Five mocked regression checks pass. Server backup: session-identity-20260910T044635Z.py. User must complete Telegram authorization for Veranda; server cannot restore invalid authorization without their confirmation. No manual price export invoked.


## 2026-09-10: Moscow monitoring window
Server verified Europe/Moscow, NTP active, synchronized. Config end changed 21 to20; start10 maintained. Main schedule uses explicit ZoneInfo without local-time fallback, precise second boundaries and closure-capped sleep. Automatic fallback poll checks window per source/message; realtime price-source branch and pinned price worker obey window. Explicit manual refresh remains available outside schedule. Six boundary/weekend tests passed before deployment. Backup /root/sellbuybot-backups/moscow-window-20260910T121226Z. Existing 15-minute main scan retained.
