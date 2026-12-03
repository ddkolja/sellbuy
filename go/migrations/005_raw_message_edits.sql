-- Правки сообщений поставщиков: ingest обновляет текст и сбрасывает processed_at,
-- парсер пересчитывает цены сообщения.
ALTER TABLE ingest.raw_messages ADD COLUMN IF NOT EXISTS edited_at timestamptz;
