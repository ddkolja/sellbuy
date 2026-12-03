-- SellBuyBot PostgreSQL Schema
-- Version: 1.0.0

-- Таблица пользователей
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username TEXT DEFAULT '',
    first_name TEXT DEFAULT '',
    plan TEXT DEFAULT 'free',
    started_at TIMESTAMPTZ DEFAULT NOW()
);

-- Настройки радара
CREATE TABLE IF NOT EXISTS radar_settings (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id),
    status TEXT DEFAULT 'stopped',
    show_wtb BOOLEAN DEFAULT true,
    show_wts BOOLEAN DEFAULT true,
    show_spam BOOLEAN DEFAULT false,
    show_ads BOOLEAN DEFAULT false,
    show_other BOOLEAN DEFAULT false,
    show_ignored BOOLEAN DEFAULT false,
    categories JSONB DEFAULT '[]',
    exclude_categories JSONB DEFAULT '[]',
    include_brands JSONB DEFAULT '[]',
    exclude_brands JSONB DEFAULT '[]',
    plus_words TEXT DEFAULT '',
    minus_words TEXT DEFAULT '',
    active_preset_ids JSONB DEFAULT '[]',
    monitor_chats JSONB DEFAULT '[]',
    work_schedule JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Настройки автопостинга
CREATE TABLE IF NOT EXISTS autopost_settings (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id),
    status TEXT DEFAULT 'stopped',
    interval_min INTEGER DEFAULT 30,
    chats JSONB DEFAULT '[]',
    categories JSONB DEFAULT '[]',
    last_sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Настройки автоответов
CREATE TABLE IF NOT EXISTS autoreply_settings (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id),
    enabled BOOLEAN DEFAULT false,
    rules JSONB DEFAULT '[]',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Прайс-лист
CREATE TABLE IF NOT EXISTS pricelist (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    brand TEXT DEFAULT '',
    product TEXT DEFAULT '',
    model TEXT DEFAULT '',
    price NUMERIC(12,2) DEFAULT 0,
    currency TEXT DEFAULT 'RUB',
    description TEXT DEFAULT '',
    category_id INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pricelist_user ON pricelist(user_id);
CREATE INDEX IF NOT EXISTS idx_pricelist_brand ON pricelist(LOWER(brand));
CREATE INDEX IF NOT EXISTS idx_pricelist_product ON pricelist(LOWER(product));

-- Шаблоны сообщений
CREATE TABLE IF NOT EXISTS templates (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    name TEXT DEFAULT '',
    text TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Объявления (listings)
CREATE TABLE IF NOT EXISTS listings (
    id BIGSERIAL PRIMARY KEY,
    chat_id BIGINT,
    message_id BIGINT,
    sender_id BIGINT DEFAULT 0,
    sender_username TEXT DEFAULT '',
    msg_type TEXT DEFAULT 'other',
    brand TEXT DEFAULT '',
    product TEXT DEFAULT '',
    model TEXT DEFAULT '',
    price NUMERIC(12,2) DEFAULT 0,
    currency TEXT DEFAULT 'RUB',
    category_id INTEGER DEFAULT 0,
    breadcrumbs TEXT DEFAULT '',
    raw_text TEXT DEFAULT '',
    is_spam BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_listings_type ON listings(msg_type);
CREATE INDEX IF NOT EXISTS idx_listings_created ON listings(created_at);
CREATE INDEX IF NOT EXISTS idx_listings_brand ON listings(LOWER(brand));
CREATE INDEX IF NOT EXISTS idx_listings_product ON listings(LOWER(product));
CREATE INDEX IF NOT EXISTS idx_listings_spam ON listings(is_spam);

-- Чёрный список
CREATE TABLE IF NOT EXISTS blacklist (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    blocked_user_id BIGINT,
    blocked_username TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    block_types TEXT DEFAULT 'both',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_blacklist_user ON blacklist(user_id);

-- Запросы на добавление в чат
CREATE TABLE IF NOT EXISTS chat_requests (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    link TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Категории
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    parent_id INTEGER DEFAULT 0,
    name TEXT DEFAULT '',
    slug TEXT DEFAULT '',
    approved BOOLEAN DEFAULT true,
    sort_order INTEGER DEFAULT 0
);

-- Пресеты фильтров радара
CREATE TABLE IF NOT EXISTS radar_filter_presets (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    name TEXT DEFAULT '',
    data JSONB DEFAULT '{}',
    linked_template_id BIGINT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Правила автоответов
CREATE TABLE IF NOT EXISTS autoreply_rules (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(user_id),
    preset_id BIGINT REFERENCES radar_filter_presets(id),
    template_id BIGINT REFERENCES templates(id),
    enabled BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Лог админских действий
CREATE TABLE IF NOT EXISTS admin_log (
    id BIGSERIAL PRIMARY KEY,
    chat_id BIGINT DEFAULT 0,
    chat_title TEXT DEFAULT '',
    text_preview TEXT DEFAULT '',
    msg_type TEXT DEFAULT 'other',
    passed_filter BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_admin_log_created ON admin_log(created_at);

-- Дневные агрегаты объявлений
CREATE TABLE IF NOT EXISTS listings_daily_agg (
    id BIGSERIAL PRIMARY KEY,
    date DATE NOT NULL,
    msg_type TEXT NOT NULL,
    brand TEXT DEFAULT '',
    product TEXT DEFAULT '',
    model TEXT DEFAULT '',
    category_id INTEGER DEFAULT 0,
    chat_id BIGINT DEFAULT 0,
    count INTEGER DEFAULT 0,
    price_sum NUMERIC(15,2) DEFAULT 0,
    price_min NUMERIC(12,2) DEFAULT 0,
    price_max NUMERIC(12,2) DEFAULT 0,
    price_count INTEGER DEFAULT 0,
    unique_senders INTEGER DEFAULT 0,
    UNIQUE(date, msg_type, brand, product, model, chat_id)
);

CREATE INDEX IF NOT EXISTS idx_agg_date ON listings_daily_agg(date);
CREATE INDEX IF NOT EXISTS idx_agg_brand ON listings_daily_agg(brand, product, model);
CREATE INDEX IF NOT EXISTS idx_agg_type ON listings_daily_agg(msg_type, date);

-- Коррекции типов сообщений
CREATE TABLE IF NOT EXISTS type_corrections (
    text_hash TEXT PRIMARY KEY,
    correct_type TEXT NOT NULL,
    sample_text TEXT DEFAULT '',
    count INTEGER DEFAULT 1,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Источники парсера
CREATE TABLE IF NOT EXISTS parser_sources (
    id BIGSERIAL PRIMARY KEY,
    chat_id BIGINT,
    chat_title TEXT DEFAULT '',
    chat_username TEXT DEFAULT '',
    is_active BOOLEAN DEFAULT true,
    access_error TEXT,
    is_global BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Начальные данные: категории
INSERT INTO categories (id, parent_id, name, slug, approved, sort_order) VALUES
    (1, 0, '📱 Смартфоны', 'смартфоны', true, 1),
    (2, 0, '💻 Компьютеры и ноутбуки', 'компьютеры', true, 2),
    (3, 0, '📟 Планшеты', 'планшеты', true, 3),
    (4, 0, '🎧 Наушники и аудио', 'наушники', true, 4),
    (5, 0, '📺 Телевизоры', 'телевизоры', true, 5),
    (6, 0, '🎮 Игровые консоли', 'консоли', true, 6),
    (7, 0, '📷 Фото и видео', 'фото', true, 7),
    (8, 0, '🏠 Бытовая техника', 'бытовая', true, 8)
ON CONFLICT (id) DO NOTHING;

-- Функция для обновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Триггеры для updated_at
CREATE TRIGGER update_radar_settings_updated_at BEFORE UPDATE ON radar_settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_autopost_settings_updated_at BEFORE UPDATE ON autopost_settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_autoreply_settings_updated_at BEFORE UPDATE ON autoreply_settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_pricelist_updated_at BEFORE UPDATE ON pricelist
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_templates_updated_at BEFORE UPDATE ON templates
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_radar_filter_presets_updated_at BEFORE UPDATE ON radar_filter_presets
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_autoreply_rules_updated_at BEFORE UPDATE ON autoreply_rules
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_parser_sources_updated_at BEFORE UPDATE ON parser_sources
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
