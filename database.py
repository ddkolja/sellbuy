import aiosqlite
import json
from datetime import datetime, timedelta

DB = "database.db"


async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            plan TEXT DEFAULT 'free',
            started_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS radar_settings (
            user_id INTEGER PRIMARY KEY,
            status TEXT DEFAULT 'stopped',
            show_wtb INTEGER DEFAULT 1,
            show_wts INTEGER DEFAULT 1,
            show_spam INTEGER DEFAULT 0,
            show_ads INTEGER DEFAULT 0,
            categories TEXT DEFAULT '[]',
            plus_words TEXT DEFAULT '',
            minus_words TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS autopost_settings (
            user_id INTEGER PRIMARY KEY,
            status TEXT DEFAULT 'stopped',
            interval_min INTEGER DEFAULT 30,
            chats TEXT DEFAULT '[]',
            categories TEXT DEFAULT '[]',
            last_sent_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS autoreply_settings (
            user_id INTEGER PRIMARY KEY,
            enabled INTEGER DEFAULT 0,
            rules TEXT DEFAULT '[]'
        );
        CREATE TABLE IF NOT EXISTS pricelist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            brand TEXT DEFAULT '',
            product TEXT DEFAULT '',
            model TEXT DEFAULT '',
            price REAL DEFAULT 0,
            currency TEXT DEFAULT 'RUB',
            description TEXT DEFAULT '',
            category_id INTEGER DEFAULT 0,
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT DEFAULT '',
            text TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            message_id INTEGER,
            sender_id INTEGER DEFAULT 0,
            sender_username TEXT DEFAULT '',
            msg_type TEXT DEFAULT 'other',
            brand TEXT DEFAULT '',
            product TEXT DEFAULT '',
            model TEXT DEFAULT '',
            price REAL DEFAULT 0,
            currency TEXT DEFAULT 'RUB',
            category_id INTEGER DEFAULT 0,
            breadcrumbs TEXT DEFAULT '',
            raw_text TEXT DEFAULT '',
            is_spam INTEGER DEFAULT 0,
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS blacklist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            blocked_user_id INTEGER,
            blocked_username TEXT DEFAULT '',
            reason TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS chat_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            link TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            parent_id INTEGER DEFAULT 0,
            name TEXT DEFAULT '',
            slug TEXT DEFAULT '',
            approved INTEGER DEFAULT 1,
            sort_order INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS radar_filter_presets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            name TEXT DEFAULT '',
            data TEXT DEFAULT '{}',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS autoreply_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            preset_id INTEGER,
            template_id INTEGER,
            enabled INTEGER DEFAULT 1,
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS admin_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER DEFAULT 0,
            chat_title TEXT DEFAULT '',
            text_preview TEXT DEFAULT '',
            msg_type TEXT DEFAULT 'other',
            passed_filter INTEGER DEFAULT 0,
            created_at TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_listings_type ON listings(msg_type);
        CREATE INDEX IF NOT EXISTS idx_listings_created ON listings(created_at);
        CREATE INDEX IF NOT EXISTS idx_pricelist_user ON pricelist(user_id);
        CREATE INDEX IF NOT EXISTS idx_blacklist_user ON blacklist(user_id);
        CREATE INDEX IF NOT EXISTS idx_admin_log_created ON admin_log(created_at);
        CREATE TABLE IF NOT EXISTS type_corrections (
            text_hash TEXT PRIMARY KEY,
            correct_type TEXT NOT NULL,
            sample_text TEXT DEFAULT '',
            count INTEGER DEFAULT 1,
            updated_at TEXT DEFAULT ''
        );
        """)
        # Migrations
        for col in ["last_sent_at"]:
            try:
                await db.execute(f"ALTER TABLE autopost_settings ADD COLUMN {col} TEXT DEFAULT ''")
            except Exception:
                pass
        for col, default in [("exclude_categories", "'[]'"), ("include_brands", "'[]'"), ("exclude_brands", "'[]'")]:
            try:
                await db.execute(f"ALTER TABLE radar_settings ADD COLUMN {col} TEXT DEFAULT {default}")
            except Exception:
                pass
        try:
            await db.execute("ALTER TABLE radar_settings ADD COLUMN show_other INTEGER DEFAULT 0")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE radar_settings ADD COLUMN show_ignored INTEGER DEFAULT 0")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE radar_settings ADD COLUMN active_preset_ids TEXT DEFAULT '[]'")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE radar_settings ADD COLUMN monitor_chats TEXT DEFAULT '[]'")
        except Exception:
            pass
        try:
            await db.execute("ALTER TABLE radar_settings ADD COLUMN work_schedule TEXT DEFAULT '{}'")
        except Exception:
            pass
        # Seed default categories
        for cat_id, name, slug in [
            (1, "📱 Смартфоны", "смартфоны"),
            (2, "💻 Компьютеры и ноутбуки", "компьютеры"),
            (3, "📟 Планшеты", "планшеты"),
            (4, "🎧 Наушники и аудио", "наушники"),
            (5, "📺 Телевизоры", "телевизоры"),
            (6, "🎮 Игровые консоли", "консоли"),
            (7, "📷 Фото и видео", "фото"),
            (8, "🏠 Бытовая техника", "бытовая"),
        ]:
            try:
                await db.execute(
                    "INSERT OR IGNORE INTO categories (id, parent_id, name, slug, approved) VALUES (?,0,?,?,1)",
                    (cat_id, name, slug)
                )
            except Exception:
                pass
        await db.commit()


async def get_user(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_user(data: dict):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO users (user_id, username, first_name, started_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name
        """, (data["user_id"], data.get("username",""), data.get("first_name",""), data.get("started_at","")))
        await db.commit()


def _parse_radar_row(d: dict) -> dict:
    for field in ("categories", "exclude_categories", "include_brands", "exclude_brands",
                  "active_preset_ids", "monitor_chats"):
        val = d.get(field, "[]")
        d[field] = json.loads(val) if isinstance(val, str) else (val or [])
    ws = d.get("work_schedule", "{}")
    try:
        d["work_schedule"] = json.loads(ws) if isinstance(ws, str) else (ws or {})
    except Exception:
        d["work_schedule"] = {}
    return d


async def get_radar_settings(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM radar_settings WHERE user_id=?", (user_id,))
        row = await cursor.fetchone()
        return _parse_radar_row(dict(row)) if row else None


async def save_radar_settings(user_id: int, data: dict):
    cats = json.dumps(data.get("categories", []))
    excl_cats = json.dumps(data.get("exclude_categories", []))
    incl_brands = json.dumps(data.get("include_brands", []))
    excl_brands = json.dumps(data.get("exclude_brands", []))
    active_pids = json.dumps(data.get("active_preset_ids", []))
    monitor_chats = json.dumps(data.get("monitor_chats", []))
    work_schedule = json.dumps(data.get("work_schedule", {}))
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO radar_settings
                (user_id, status, show_wtb, show_wts, show_spam, show_ads, show_other,
                 categories, plus_words, minus_words,
                 exclude_categories, include_brands, exclude_brands, active_preset_ids,
                 monitor_chats, work_schedule)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                status=excluded.status, show_wtb=excluded.show_wtb, show_wts=excluded.show_wts,
                show_spam=excluded.show_spam, show_ads=excluded.show_ads, show_other=excluded.show_other,
                categories=excluded.categories, plus_words=excluded.plus_words,
                minus_words=excluded.minus_words, exclude_categories=excluded.exclude_categories,
                include_brands=excluded.include_brands, exclude_brands=excluded.exclude_brands,
                active_preset_ids=excluded.active_preset_ids, monitor_chats=excluded.monitor_chats,
                work_schedule=excluded.work_schedule
        """, (user_id, data.get("status","stopped"), data.get("show_wtb",0), data.get("show_wts",0),
              data.get("show_spam",0), data.get("show_ads",0), data.get("show_other",0), cats,
              data.get("plus_words",""), data.get("minus_words",""),
              excl_cats, incl_brands, excl_brands, active_pids, monitor_chats, work_schedule))
        await db.commit()


async def update_listing_type(listing_id: int, new_type: str):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE listings SET msg_type=? WHERE id=?", (new_type, listing_id))
        await db.commit()


async def save_type_correction(text_hash: str, correct_type: str, sample_text: str = '') -> None:
    now = datetime.now().isoformat()
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO type_corrections (text_hash, correct_type, sample_text, count, updated_at)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(text_hash) DO UPDATE SET
                correct_type=excluded.correct_type,
                count=count+1,
                updated_at=excluded.updated_at
        """, (text_hash, correct_type, sample_text[:200], now))
        await db.commit()


async def get_type_correction(text_hash: str) -> str | None:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "SELECT correct_type FROM type_corrections WHERE text_hash=?", (text_hash,)
        )
        row = await cursor.fetchone()
        return row[0] if row else None


async def get_autopost_settings(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM autopost_settings WHERE user_id=?", (user_id,))
        row = await cursor.fetchone()
        if row:
            d = dict(row)
            d["chats"] = json.loads(d.get("chats", "[]"))
            d["categories"] = json.loads(d.get("categories", "[]"))
            return d
        return None


async def save_autopost_settings(user_id: int, data: dict):
    chats = json.dumps(data.get("chats", []))
    cats = json.dumps(data.get("categories", []))
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO autopost_settings (user_id, status, interval_min, chats, categories, last_sent_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                status=excluded.status, interval_min=excluded.interval_min,
                chats=excluded.chats, categories=excluded.categories
        """, (user_id, data.get("status","stopped"), data.get("interval_min",30), chats, cats,
              data.get("last_sent_at","")))
        await db.commit()


async def update_autopost_last_sent(user_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "UPDATE autopost_settings SET last_sent_at=? WHERE user_id=?",
            (datetime.now().isoformat(), user_id)
        )
        await db.commit()


async def get_autopost_users() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM autopost_settings WHERE status='active'")
        rows = await cursor.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["chats"] = json.loads(d.get("chats", "[]"))
            d["categories"] = json.loads(d.get("categories", "[]"))
            result.append(d)
        return result


async def get_autoreply_settings(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM autoreply_settings WHERE user_id=?", (user_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_autoreply_settings(user_id: int, data: dict):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO autoreply_settings (user_id, enabled, rules)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET enabled=excluded.enabled, rules=excluded.rules
        """, (user_id, data.get("enabled",0), data.get("rules","[]")))
        await db.commit()


async def get_pricelist(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM pricelist WHERE user_id=? ORDER BY id DESC", (user_id,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def get_pricelist_item(item_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM pricelist WHERE id=?", (item_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def add_pricelist_item(user_id: int, data: dict) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("""
            INSERT INTO pricelist (user_id, brand, product, model, price, currency, description, category_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, data.get("brand",""), data.get("product",""), data.get("model",""),
              data.get("price",0), data.get("currency","RUB"), data.get("description",""),
              data.get("category_id",0), datetime.now().isoformat()))
        await db.commit()
        return cursor.lastrowid


async def delete_pricelist_item(user_id: int, item_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("DELETE FROM pricelist WHERE id=? AND user_id=?", (item_id, user_id))
        await db.commit()


async def upsert_pricelist_items(user_id: int, items: list):
    """Полная синхронизация прайса (удаляет старые, вставляет новые)"""
    async with aiosqlite.connect(DB) as db:
        await db.execute("DELETE FROM pricelist WHERE user_id=?", (user_id,))
        now = datetime.now().isoformat()
        for item in items:
            await db.execute("""
                INSERT INTO pricelist (user_id, brand, product, model, price, currency, description, category_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (user_id, item.get("brand",""), item.get("product",""), item.get("model",""),
                  item.get("price",0), item.get("currency","RUB"), item.get("description",""),
                  item.get("category_id",0), now))
        await db.commit()


async def get_templates(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM templates WHERE user_id=? ORDER BY id DESC", (user_id,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def get_template(user_id: int, tpl_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM templates WHERE id=? AND user_id=?", (tpl_id, user_id))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def add_template(user_id: int, name: str, text: str) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("""
            INSERT INTO templates (user_id, name, text, created_at) VALUES (?, ?, ?, ?)
        """, (user_id, name, text, datetime.now().isoformat()))
        await db.commit()
        return cursor.lastrowid


async def update_template(user_id: int, tpl_id: int, name: str, text: str):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "UPDATE templates SET name=?, text=? WHERE id=? AND user_id=?",
            (name, text, tpl_id, user_id)
        )
        await db.commit()


async def delete_template(user_id: int, tpl_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("DELETE FROM templates WHERE id=? AND user_id=?", (tpl_id, user_id))
        await db.commit()


async def get_filter_presets(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM radar_filter_presets WHERE user_id=? ORDER BY id DESC", (user_id,)
        )
        rows = await cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["data"] = json.loads(d["data"])
            except Exception:
                d["data"] = {}
            result.append(d)
        return result


async def save_filter_preset(user_id: int, name: str, data: dict) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "INSERT INTO radar_filter_presets (user_id, name, data, created_at) VALUES (?, ?, ?, ?)",
            (user_id, name, json.dumps(data), datetime.now().isoformat())
        )
        await db.commit()
        return cursor.lastrowid


async def delete_filter_preset(user_id: int, preset_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "DELETE FROM radar_filter_presets WHERE id=? AND user_id=?", (preset_id, user_id)
        )
        await db.commit()


async def get_autoreply_rules(user_id: int) -> list:
    """Возвращает все правила пользователя с именами пресетов и шаблонов."""
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT r.id, r.user_id, r.preset_id, r.template_id, r.enabled, r.created_at,
                   p.name AS preset_name, t.name AS template_name, t.text AS template_text
            FROM autoreply_rules r
            LEFT JOIN radar_filter_presets p ON p.id = r.preset_id AND p.user_id = r.user_id
            LEFT JOIN templates t ON t.id = r.template_id AND t.user_id = r.user_id
            WHERE r.user_id = ?
            ORDER BY r.id DESC
        """, (user_id,))
        return [dict(row) for row in await cursor.fetchall()]


async def save_autoreply_rule(user_id: int, preset_id: int, template_id: int) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "INSERT INTO autoreply_rules (user_id, preset_id, template_id, enabled, created_at)"
            " VALUES (?, ?, ?, 1, ?)",
            (user_id, preset_id, template_id, datetime.now().isoformat())
        )
        await db.commit()
        return cursor.lastrowid


async def delete_autoreply_rule(user_id: int, rule_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "DELETE FROM autoreply_rules WHERE id=? AND user_id=?", (rule_id, user_id)
        )
        await db.commit()


async def toggle_autoreply_rule(user_id: int, rule_id: int, enabled: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "UPDATE autoreply_rules SET enabled=? WHERE id=? AND user_id=?",
            (enabled, rule_id, user_id)
        )
        await db.commit()


async def get_active_rules_with_data(user_id: int) -> list:
    """Только включённые правила с данными пресета и текстом шаблона — для матчинга."""
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT r.id, r.preset_id, r.template_id,
                   p.data AS preset_data, p.name AS preset_name,
                   t.text AS template_text, t.name AS template_name
            FROM autoreply_rules r
            LEFT JOIN radar_filter_presets p ON p.id = r.preset_id AND p.user_id = r.user_id
            LEFT JOIN templates t ON t.id = r.template_id AND t.user_id = r.user_id
            WHERE r.user_id = ? AND r.enabled = 1
        """, (user_id,))
        result = []
        for row in await cursor.fetchall():
            d = dict(row)
            try:
                d["preset_data"] = json.loads(d["preset_data"] or "{}")
            except Exception:
                d["preset_data"] = {}
            result.append(d)
        return result


async def get_filter_presets_by_ids(user_id: int, preset_ids: list) -> list:
    if not preset_ids:
        return []
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        placeholders = ",".join("?" * len(preset_ids))
        cursor = await db.execute(
            f"SELECT * FROM radar_filter_presets WHERE user_id=? AND id IN ({placeholders})",
            [user_id] + [int(i) for i in preset_ids]
        )
        rows = await cursor.fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["data"] = json.loads(d["data"])
            except Exception:
                d["data"] = {}
            result.append(d)
        return result


async def save_listing(data: dict) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("""
            INSERT INTO listings (chat_id, message_id, sender_id, sender_username, msg_type,
                brand, product, model, price, currency, category_id, breadcrumbs, raw_text, is_spam, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (data.get("chat_id",0), data.get("message_id",0), data.get("sender_id",0),
              data.get("sender_username",""), data.get("msg_type","other"),
              data.get("brand",""), data.get("product",""), data.get("model",""),
              data.get("price",0), data.get("currency","RUB"), data.get("category_id",0),
              data.get("breadcrumbs",""), data.get("raw_text",""), data.get("is_spam",0),
              datetime.now().isoformat()))
        await db.commit()
        return cursor.lastrowid


async def get_listing(listing_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM listings WHERE id=?", (listing_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def update_listing_enrichment(listing_id: int, brand: str, product: str, model: str, msg_type: str | None = None):
    async with aiosqlite.connect(DB) as db:
        if msg_type:
            await db.execute(
                "UPDATE listings SET brand=?, product=?, model=?, msg_type=? WHERE id=?",
                (brand, product, model, msg_type, listing_id)
            )
        else:
            await db.execute(
                "UPDATE listings SET brand=?, product=?, model=? WHERE id=?",
                (brand, product, model, listing_id)
            )
        await db.commit()


async def mark_listing_spam(listing_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE listings SET is_spam=1, msg_type='spam' WHERE id=?", (listing_id,))
        await db.commit()


async def update_listing_category(listing_id: int, category_id: int, breadcrumbs: str):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE listings SET category_id=?, breadcrumbs=? WHERE id=?",
                         (category_id, breadcrumbs, listing_id))
        await db.commit()


async def get_stats() -> dict:
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=30)).isoformat()
        cursor = await db.execute("SELECT COUNT(*) FROM listings WHERE created_at>?", (since,))
        total = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM listings WHERE msg_type='wtb' AND created_at>?", (since,))
        wtb = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM listings WHERE msg_type='wts' AND created_at>?", (since,))
        wts = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM listings WHERE is_spam=1 AND created_at>?", (since,))
        spam = (await cursor.fetchone())[0]
        return {"total": total, "wtb": wtb, "wts": wts, "spam": spam}


async def get_analytics_price_stats(category_id: int = 0, brand: str = "",
                                     product: str = "", days: int = 30) -> dict:
    """Мин/средн/макс цена для аналитики"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        conditions = ["msg_type='wts'", "price>0", "created_at>?"]
        params: list = [since]
        if category_id:
            conditions.append("category_id=?")
            params.append(category_id)
        if brand:
            conditions.append("LOWER(brand)=LOWER(?)")
            params.append(brand)
        if product:
            conditions.append("LOWER(product)=LOWER(?)")
            params.append(product)
        where = " AND ".join(conditions)
        cursor = await db.execute(
            f"SELECT MIN(price), AVG(price), MAX(price), COUNT(*) FROM listings WHERE {where}", params
        )
        row = await cursor.fetchone()
        if row and row[3]:
            return {"min": row[0] or 0, "avg": round(row[1] or 0, 2), "max": row[2] or 0, "count": row[3]}
        return {"min": 0, "avg": 0, "max": 0, "count": 0}


async def get_analytics_timeline(msg_type: str = "all", category_id: int = 0, days: int = 30) -> list:
    """Дневная статистика для графика"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        conditions = ["created_at>?"]
        params: list = [since]
        if msg_type in ("wtb", "wts"):
            conditions.append("msg_type=?")
            params.append(msg_type)
        elif msg_type == "no_spam":
            conditions.append("is_spam=0")
        if category_id:
            conditions.append("category_id=?")
            params.append(category_id)
        where = " AND ".join(conditions)
        cursor = await db.execute(
            f"SELECT DATE(created_at) as day, msg_type, COUNT(*) as cnt "
            f"FROM listings WHERE {where} GROUP BY day, msg_type ORDER BY day",
            params
        )
        return [{"day": r[0], "msg_type": r[1], "cnt": r[2]} for r in await cursor.fetchall()]


async def get_analytics_categories_stats(days: int = 30) -> list:
    """Категории с количеством листингов для фильтра"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT c.id, c.name, COUNT(l.id) as cnt
            FROM categories c
            LEFT JOIN listings l ON l.category_id=c.id AND l.created_at>?
            WHERE c.approved=1 AND c.parent_id=0
            GROUP BY c.id ORDER BY cnt DESC LIMIT 30
        """, (since,))
        return [{"id": r[0], "name": r[1], "cnt": r[2]} for r in await cursor.fetchall()]


async def get_top_wtb(limit: int = 10) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        since = (datetime.now() - timedelta(days=30)).isoformat()
        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND created_at>? GROUP BY brand, product, model ORDER BY cnt DESC LIMIT ?
        """, (since, limit))
        return [dict(r) for r in await cursor.fetchall()]


async def get_top_wts(limit: int = 10) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        since = (datetime.now() - timedelta(days=30)).isoformat()
        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt FROM listings
            WHERE msg_type='wts' AND created_at>? GROUP BY brand, product, model ORDER BY cnt DESC LIMIT ?
        """, (since, limit))
        return [dict(r) for r in await cursor.fetchall()]


async def get_analytics_demand(days: int = 30) -> dict:
    """Аналитика спроса (WTB) для вкладки 'Спрос'"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()

        cursor = await db.execute(
            "SELECT COUNT(*) FROM listings WHERE msg_type='wtb' AND created_at>?", (since,)
        )
        total_wtb = (await cursor.fetchone())[0]

        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt
            FROM listings WHERE msg_type='wtb' AND brand!='' AND product!='' AND created_at>?
            GROUP BY brand, product, model ORDER BY cnt DESC LIMIT 20
        """, (since,))
        top_positions = []
        for r in await cursor.fetchall():
            parts = [p for p in [r[0], r[1], r[2]] if p]
            top_positions.append({
                "label": " ".join(parts),
                "brand": r[0] or "", "product": r[1] or "", "model": r[2] or "",
                "count": r[3],
            })

        cursor = await db.execute("""
            SELECT brand, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND brand!='' AND created_at>?
            GROUP BY brand ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_brands = [{"brand": r[0], "count": r[1]} for r in await cursor.fetchall()]

        cursor = await db.execute(
            "SELECT COUNT(*) FROM listings WHERE msg_type='other' AND is_spam=0 AND created_at>?", (since,)
        )
        total_other = (await cursor.fetchone())[0]

        cursor = await db.execute("""
            SELECT raw_text, created_at FROM listings
            WHERE msg_type='other' AND is_spam=0 AND created_at>?
            ORDER BY created_at DESC LIMIT 50
        """, (since,))
        unrecognized = [
            {"text": (r[0] or "")[:200], "created_at": r[1] or ""}
            for r in await cursor.fetchall()
        ]

        return {
            "total_wtb": total_wtb,
            "top_positions": top_positions,
            "top_brands": top_brands,
            "total_other": total_other,
            "unrecognized": unrecognized,
        }


async def get_analytics_supply(days: int = 30) -> dict:
    """Аналитика предложения (WTS) для вкладки 'Предложение'"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()

        cursor = await db.execute(
            "SELECT COUNT(*) FROM listings WHERE msg_type='wts' AND created_at>?", (since,)
        )
        total_wts = (await cursor.fetchone())[0]

        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt,
                   AVG(CASE WHEN price>0 THEN price ELSE NULL END) as avg_price
            FROM listings WHERE msg_type='wts' AND brand!='' AND product!='' AND created_at>?
            GROUP BY brand, product, model ORDER BY cnt DESC LIMIT 20
        """, (since,))
        top_positions = []
        for r in await cursor.fetchall():
            parts = [p for p in [r[0], r[1], r[2]] if p]
            top_positions.append({
                "label": " ".join(parts),
                "brand": r[0] or "", "product": r[1] or "", "model": r[2] or "",
                "count": r[3], "avg_price": round(r[4]) if r[4] else 0,
            })

        cursor = await db.execute("""
            SELECT brand, COUNT(*) as cnt,
                   AVG(CASE WHEN price>0 THEN price ELSE NULL END) as avg_price
            FROM listings WHERE msg_type='wts' AND brand!='' AND created_at>?
            GROUP BY brand ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_brands = [
            {"brand": r[0], "count": r[1], "avg_price": round(r[2]) if r[2] else 0}
            for r in await cursor.fetchall()
        ]

        return {"total_wts": total_wts, "top_positions": top_positions, "top_brands": top_brands}


async def get_analytics_service(days: int = 30) -> dict:
    """Статистика по сервисным предложениям (ремонт, разблокировка и т.д.)"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()

        cursor = await db.execute(
            "SELECT COUNT(*) FROM listings WHERE msg_type='service' AND is_spam=0 AND created_at>?", (since,)
        )
        total = (await cursor.fetchone())[0]

        cursor = await db.execute("""
            SELECT brand, COUNT(*) as cnt FROM listings
            WHERE msg_type='service' AND is_spam=0 AND brand!='' AND created_at>?
            GROUP BY brand ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_brands = [{"brand": r[0], "count": r[1]} for r in await cursor.fetchall()]

        cursor = await db.execute("""
            SELECT raw_text, created_at, sender_username FROM listings
            WHERE msg_type='service' AND is_spam=0 AND created_at>?
            ORDER BY created_at DESC LIMIT 30
        """, (since,))
        recent = [
            {"text": (r[0] or "")[:200], "created_at": r[1] or "", "username": r[2] or ""}
            for r in await cursor.fetchall()
        ]

        return {"total": total, "top_brands": top_brands, "recent": recent}


# ══ НОВЫЕ ФУНКЦИИ АНАЛИТИКИ ══

async def get_demand_position_detail(brand: str, product: str, model: str, days: int = 30) -> dict:
    """Детальная статистика по конкретной позиции: по дням недели + топ пользователей."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        # По дням недели (SQLite: 0=Вс, 1=Пн ... 6=Сб)
        cursor = await db.execute("""
            SELECT strftime('%w', created_at) as dow, COUNT(*) as cnt
            FROM listings
            WHERE msg_type='wtb' AND is_spam=0 AND created_at>? AND brand=? AND product=? AND model=?
            GROUP BY dow
        """, (since, brand, product, model))
        dow_raw = {r[0]: r[1] for r in await cursor.fetchall()}
        DOW = ['Вс', 'Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб']
        by_weekday = [{"day": DOW[i], "count": dow_raw.get(str(i), 0)} for i in range(7)]
        by_weekday = by_weekday[1:] + [by_weekday[0]]  # Mon→Sun order
        # Топ пользователей
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND is_spam=0 AND created_at>?
              AND brand=? AND product=? AND model=? AND sender_username!=''
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 10
        """, (since, brand, product, model))
        top_users = [{"username": r[0], "count": r[1]} for r in await cursor.fetchall()]
        # Итого
        cursor = await db.execute("""
            SELECT COUNT(*) FROM listings
            WHERE msg_type='wtb' AND is_spam=0 AND created_at>? AND brand=? AND product=? AND model=?
        """, (since, brand, product, model))
        total = (await cursor.fetchone())[0]
        return {"total": total, "by_weekday": by_weekday, "top_users": top_users}


async def get_analytics_demand_paged(days: int = 30, offset: int = 0, limit: int = 20,
                                      exclude_brands: list = None) -> dict:
    """Пагинированный спрос с фильтром по брендам."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        excl = exclude_brands or []
        brand_filter = ""
        params_extra = []
        if excl:
            placeholders = ','.join('?' * len(excl))
            brand_filter = f"AND brand NOT IN ({placeholders})"
            params_extra = excl
        cursor = await db.execute(f"""
            SELECT brand, product, model, COUNT(*) as cnt
            FROM listings WHERE msg_type='wtb' AND brand!='' AND product!='' AND is_spam=0 AND created_at>?
            {brand_filter}
            GROUP BY brand, product, model ORDER BY cnt DESC LIMIT ? OFFSET ?
        """, [since] + params_extra + [limit, offset])
        positions = []
        for r in await cursor.fetchall():
            parts = [p for p in [r[0], r[1], r[2]] if p]
            positions.append({"label": " ".join(parts), "brand": r[0] or "",
                               "product": r[1] or "", "model": r[2] or "", "count": r[3]})
        cursor = await db.execute(f"""
            SELECT COUNT(*) FROM (
                SELECT 1 FROM listings
                WHERE msg_type='wtb' AND brand!='' AND product!='' AND is_spam=0 AND created_at>?
                {brand_filter}
                GROUP BY brand, product, model
            )
        """, [since] + params_extra)
        total_pos = (await cursor.fetchone())[0]
        has_more = (offset + len(positions)) < total_pos
        return {"items": positions, "positions": positions, "total": total_pos,
                "offset": offset, "limit": limit, "has_more": has_more}


async def get_demand_top_brands(days: int = 30) -> list:
    """Топ брендов в спросе — для чекбоксов фильтра."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT brand, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND brand!='' AND is_spam=0 AND created_at>?
            GROUP BY brand ORDER BY cnt DESC LIMIT 12
        """, (since,))
        return [{"brand": r[0], "count": r[1]} for r in await cursor.fetchall()]


async def get_analytics_supply_sellers(days: int = 30) -> dict:
    """Рейтинги продавцов для вкладки Предложение."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt,
                   AVG(CASE WHEN price>0 THEN price END) as avg_p,
                   MIN(CASE WHEN price>0 THEN price END) as min_p,
                   MAX(CASE WHEN price>0 THEN price END) as max_p
            FROM listings
            WHERE msg_type='wts' AND is_spam=0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 15
        """, (since,))
        most_active = [
            {"username": r[0], "count": r[1],
             "avg_price": round(r[2]) if r[2] else 0,
             "min_price": round(r[3]) if r[3] else 0,
             "max_price": round(r[4]) if r[4] else 0}
            for r in await cursor.fetchall()
        ]
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt, AVG(price) as avg_p
            FROM listings
            WHERE msg_type='wts' AND is_spam=0 AND price>0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username HAVING cnt>=2 ORDER BY avg_p ASC LIMIT 10
        """, (since,))
        lowest = [{"username": r[0], "count": r[1], "avg_price": round(r[2]) if r[2] else 0}
                  for r in await cursor.fetchall()]
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt, AVG(price) as avg_p
            FROM listings
            WHERE msg_type='wts' AND is_spam=0 AND price>0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username HAVING cnt>=2 ORDER BY avg_p DESC LIMIT 10
        """, (since,))
        highest = [{"username": r[0], "count": r[1], "avg_price": round(r[2]) if r[2] else 0}
                   for r in await cursor.fetchall()]
        return {"most_active": most_active, "lowest": lowest, "highest": highest}


async def get_analytics_service_categories(days: int = 30, filter_cat: str = "") -> dict:
    """Сервисная аналитика: категории услуг + топ мастеров."""
    # SQLite CASE для категоризации по ключевым словам в raw_text
    cat_sql = """
        CASE
          WHEN LOWER(raw_text) LIKE '%icloud%' OR LOWER(raw_text) LIKE '%айклауд%'
               OR LOWER(raw_text) LIKE '%apple id%' OR LOWER(raw_text) LIKE '%mdm%' THEN 'iCloud / Apple ID'
          WHEN LOWER(raw_text) LIKE '%jailbreak%' OR LOWER(raw_text) LIKE '%джейлбрейк%' THEN 'Jailbreak'
          WHEN LOWER(raw_text) LIKE '%прошивк%' OR LOWER(raw_text) LIKE '%прошью%'
               OR LOWER(raw_text) LIKE '%перепрошивк%' OR LOWER(raw_text) LIKE '%даунгрейд%' THEN 'Прошивка'
          WHEN LOWER(raw_text) LIKE '%разблокир%' OR LOWER(raw_text) LIKE '%unlock%'
               OR LOWER(raw_text) LIKE '%анлок%' OR LOWER(raw_text) LIKE '%разлочк%'
               OR LOWER(raw_text) LIKE '%frp%' THEN 'Разблокировка'
          WHEN LOWER(raw_text) LIKE '%восстановлен%' OR LOWER(raw_text) LIKE '%чистк%' THEN 'Восстановление'
          WHEN LOWER(raw_text) LIKE '%ремонт%' OR LOWER(raw_text) LIKE '%замена%'
               OR LOWER(raw_text) LIKE '%пайк%' OR LOWER(raw_text) LIKE '%диагностик%' THEN 'Ремонт'
          ELSE 'Прочее'
        END
    """
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cat_filter_sql = f"AND ({cat_sql}) = ?" if filter_cat else ""
        cat_filter_params = [filter_cat] if filter_cat else []
        # Подсчёт по категориям
        cursor = await db.execute(f"""
            SELECT ({cat_sql}) as cat, COUNT(*) as cnt
            FROM listings WHERE msg_type='service' AND is_spam=0 AND created_at>?
            GROUP BY cat ORDER BY cnt DESC
        """, (since,))
        categories = [{"name": r[0], "count": r[1]} for r in await cursor.fetchall()]
        # Топ мастеров (с фильтром по категории если задан)
        cursor = await db.execute(f"""
            SELECT sender_username, COUNT(*) as cnt FROM listings
            WHERE msg_type='service' AND is_spam=0 AND sender_username!='' AND created_at>?
            {cat_filter_sql}
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 10
        """, [since] + cat_filter_params)
        top_users = [{"username": r[0], "count": r[1]} for r in await cursor.fetchall()]
        # Последние объявления (с фильтром)
        cursor = await db.execute(f"""
            SELECT raw_text, created_at, sender_username FROM listings
            WHERE msg_type='service' AND is_spam=0 AND created_at>?
            {cat_filter_sql}
            ORDER BY created_at DESC LIMIT 20
        """, [since] + cat_filter_params)
        recent = [{"text": (r[0] or "")[:200], "date": (r[1] or "")[:16], "sender": r[2] or ""}
                  for r in await cursor.fetchall()]
        cursor = await db.execute(f"""
            SELECT COUNT(*) FROM listings
            WHERE msg_type='service' AND is_spam=0 AND created_at>? {cat_filter_sql}
        """, [since] + cat_filter_params)
        total = (await cursor.fetchone())[0]
        return {"total": total, "categories": categories, "top_users": top_users, "recent": recent}


async def get_analytics_overview_v2(days: int = 30) -> dict:
    """Полезный обзор: топ продавцов/покупателей/мастеров, пик активности."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt FROM listings
            WHERE msg_type='wts' AND is_spam=0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_sellers = [{"username": r[0], "count": r[1]} for r in await cursor.fetchall()]
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND is_spam=0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_buyers = [{"username": r[0], "count": r[1]} for r in await cursor.fetchall()]
        cursor = await db.execute("""
            SELECT sender_username, COUNT(*) as cnt FROM listings
            WHERE msg_type='service' AND is_spam=0 AND sender_username!='' AND created_at>?
            GROUP BY sender_username ORDER BY cnt DESC LIMIT 10
        """, (since,))
        top_service = [{"username": r[0], "count": r[1]} for r in await cursor.fetchall()]
        # Активность по часам
        cursor = await db.execute("""
            SELECT strftime('%H', created_at) as h, COUNT(*) as cnt
            FROM listings WHERE is_spam=0 AND created_at>?
            GROUP BY h ORDER BY h
        """, (since,))
        by_hour_raw = {r[0]: r[1] for r in await cursor.fetchall()}
        by_hour = [{"hour": f"{h:02d}", "count": by_hour_raw.get(f"{h:02d}", 0)} for h in range(24)]
        # Активность по дням недели
        cursor = await db.execute("""
            SELECT strftime('%w', created_at) as dow, COUNT(*) as cnt
            FROM listings WHERE is_spam=0 AND created_at>?
            GROUP BY dow
        """, (since,))
        dow_raw = {r[0]: r[1] for r in await cursor.fetchall()}
        DOW = ['Вс', 'Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб']
        by_dow = [{"day": DOW[i], "count": dow_raw.get(str(i), 0)} for i in range(7)]
        by_dow = by_dow[1:] + [by_dow[0]]
        # Топ брендов по спросу
        cursor = await db.execute("""
            SELECT brand, COUNT(*) as cnt FROM listings
            WHERE msg_type='wtb' AND brand!='' AND is_spam=0 AND created_at>?
            GROUP BY brand ORDER BY cnt DESC LIMIT 8
        """, (since,))
        top_demand_brands = [{"brand": r[0], "count": r[1]} for r in await cursor.fetchall()]
        # Итоги
        cursor = await db.execute("""
            SELECT
              SUM(CASE WHEN msg_type='wtb' AND is_spam=0 THEN 1 ELSE 0 END),
              SUM(CASE WHEN msg_type='wts' AND is_spam=0 THEN 1 ELSE 0 END),
              SUM(CASE WHEN msg_type='service' AND is_spam=0 THEN 1 ELSE 0 END),
              COUNT(*)
            FROM listings WHERE created_at>?
        """, (since,))
        r = await cursor.fetchone()
        totals = {"wtb": r[0] or 0, "wts": r[1] or 0, "service": r[2] or 0, "total": r[3] or 0}
        return {
            "top_sellers": top_sellers, "top_buyers": top_buyers, "top_service": top_service,
            "by_hour": by_hour, "by_dow": by_dow,
            "top_demand_brands": top_demand_brands, "totals": totals,
        }


async def search_autocomplete(q: str, msg_type: str = "wtb", limit: int = 8) -> list:
    """Подсказки автодополнения для поиска."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=30)).isoformat()
        q_like = f"%{q.lower()}%"
        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt
            FROM listings
            WHERE msg_type=? AND brand!='' AND product!='' AND is_spam=0 AND created_at>?
              AND LOWER(brand||' '||product||' '||model) LIKE ?
            GROUP BY brand, product, model ORDER BY cnt DESC LIMIT ?
        """, (msg_type, since, q_like, limit))
        rows = await cursor.fetchall()
        return [{"label": " ".join(p for p in [r[0], r[1], r[2]] if p), "count": r[3]} for r in rows]


async def get_analytics_margin(days: int = 30) -> list:
    """Позиции с совпадением спроса и предложения для вкладки 'Маржинальность'"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT
                w.brand, w.product, w.model,
                w.demand_count, w.avg_buy_price,
                s.supply_count, s.avg_sell_price
            FROM (
                SELECT brand, product, model, COUNT(*) as demand_count,
                       AVG(CASE WHEN price>0 THEN price ELSE NULL END) as avg_buy_price
                FROM listings WHERE msg_type='wtb' AND brand!='' AND created_at>?
                GROUP BY brand, product, model
            ) w
            JOIN (
                SELECT brand, product, model, COUNT(*) as supply_count,
                       AVG(CASE WHEN price>0 THEN price ELSE NULL END) as avg_sell_price
                FROM listings WHERE msg_type='wts' AND brand!='' AND created_at>?
                GROUP BY brand, product, model
            ) s ON LOWER(w.brand)=LOWER(s.brand)
              AND LOWER(COALESCE(w.product,''))=LOWER(COALESCE(s.product,''))
              AND LOWER(COALESCE(w.model,''))=LOWER(COALESCE(s.model,''))
            ORDER BY w.demand_count DESC LIMIT 20
        """, (since, since))
        items = []
        for r in await cursor.fetchall():
            parts = [p for p in [r[0], r[1], r[2]] if p]
            avg_buy = round(r[4]) if r[4] else 0
            avg_sell = round(r[6]) if r[6] else 0
            items.append({
                "label": " ".join(parts),
                "brand": r[0] or "", "product": r[1] or "", "model": r[2] or "",
                "demand_count": r[3], "avg_buy_price": avg_buy,
                "supply_count": r[5], "avg_sell_price": avg_sell,
                "margin": avg_sell - avg_buy if avg_buy and avg_sell else None,
            })
        return items


async def search_listings(query: str, days: int = 30, limit: int = 50) -> list:
    """Поиск по листингам: бренд, модель, оригинальный текст"""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        q = f"%{query.lower()}%"
        cursor = await db.execute("""
            SELECT id, msg_type, brand, product, model, price, currency,
                   raw_text, created_at, sender_username
            FROM listings
            WHERE created_at>? AND is_spam=0
              AND (LOWER(brand) LIKE ? OR LOWER(product) LIKE ? OR
                   LOWER(model) LIKE ? OR LOWER(raw_text) LIKE ?)
            ORDER BY created_at DESC LIMIT ?
        """, (since, q, q, q, q, limit))
        rows = await cursor.fetchall()
        result = []
        for r in rows:
            result.append({
                "id": r[0], "msg_type": r[1],
                "brand": r[2] or "", "product": r[3] or "", "model": r[4] or "",
                "price": r[5] or 0, "currency": r[6] or "RUB",
                "text": (r[7] or "")[:300],
                "created_at": r[8] or "", "sender": r[9] or "",
            })
        return result


async def search_demand_counts(query: str) -> dict:
    """Для вкладки Поиск (режим Спрос): количество запросов за 7/14/30 дней + примеры."""
    async with aiosqlite.connect(DB) as db:
        q = f"%{query.lower()}%"
        now = datetime.now()
        counts = {}
        for d in [7, 14, 30]:
            since = (now - timedelta(days=d)).isoformat()
            cursor = await db.execute("""
                SELECT COUNT(*) FROM listings
                WHERE msg_type='wtb' AND is_spam=0 AND created_at>?
                  AND (LOWER(brand||' '||product||' '||model) LIKE ? OR LOWER(raw_text) LIKE ?)
            """, (since, q, q))
            counts[f"d{d}"] = (await cursor.fetchone())[0]
        since30 = (now - timedelta(days=30)).isoformat()
        cursor = await db.execute("""
            SELECT raw_text, created_at, sender_username FROM listings
            WHERE msg_type='wtb' AND is_spam=0 AND created_at>?
              AND (LOWER(brand||' '||product||' '||model) LIKE ? OR LOWER(raw_text) LIKE ?)
            ORDER BY created_at DESC LIMIT 10
        """, (since30, q, q))
        examples = [
            {"text": (r[0] or "")[:200], "date": (r[1] or "")[:10], "sender": r[2] or ""}
            for r in await cursor.fetchall()
        ]
        return {**counts, "examples": examples}


async def search_supply_prices(query: str, days: int = 30) -> list:
    """Для вкладки Поиск (режим Предложение): цены на конкретную позицию."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        q = f"%{query.lower()}%"
        cursor = await db.execute("""
            SELECT brand, product, model, price, currency, raw_text, created_at, sender_username
            FROM listings
            WHERE msg_type='wts' AND is_spam=0 AND price>0 AND created_at>?
              AND (LOWER(brand||' '||product||' '||model) LIKE ? OR LOWER(raw_text) LIKE ?)
            ORDER BY price ASC, created_at DESC LIMIT 50
        """, (since, q, q))
        rows = await cursor.fetchall()
        return [
            {
                "brand": r[0] or "", "product": r[1] or "", "model": r[2] or "",
                "price": r[3] or 0, "currency": r[4] or "RUB",
                "text": (r[5] or "")[:200], "date": (r[6] or "")[:10], "sender": r[7] or "",
            }
            for r in rows
        ]


async def get_popular_positions(msg_type: str = "wtb", days: int = 30, limit: int = 15) -> list:
    """Топ позиций для быстрого выбора в поиске."""
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(days=days)).isoformat()
        cursor = await db.execute("""
            SELECT brand, product, model, COUNT(*) as cnt
            FROM listings
            WHERE msg_type=? AND brand!='' AND product!='' AND is_spam=0 AND created_at>?
            GROUP BY brand, product, model ORDER BY cnt DESC LIMIT ?
        """, (msg_type, since, limit))
        rows = await cursor.fetchall()
        result = []
        for r in rows:
            parts = [p for p in [r[0], r[1], r[2]] if p]
            result.append({"label": " ".join(parts), "count": r[3]})
        return result


async def add_blacklist(user_id: int, blocked_user_id: int, blocked_username: str = "", reason: str = ""):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO blacklist (user_id, blocked_user_id, blocked_username, reason, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, blocked_user_id, blocked_username, reason, datetime.now().isoformat()))
        await db.commit()


async def remove_blacklist(user_id: int, blocked_user_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("DELETE FROM blacklist WHERE user_id=? AND blocked_user_id=?",
                         (user_id, blocked_user_id))
        await db.commit()


async def get_blacklist(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM blacklist WHERE user_id=?", (user_id,))
        return [dict(r) for r in await cursor.fetchall()]


async def is_blacklisted(user_id: int, blocked_user_id: int) -> bool:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("SELECT 1 FROM blacklist WHERE user_id=? AND blocked_user_id=?",
                                  (user_id, blocked_user_id))
        return await cursor.fetchone() is not None


async def submit_chat_request(user_id: int, link: str):
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            INSERT INTO chat_requests (user_id, link, status, created_at) VALUES (?, ?, 'pending', ?)
        """, (user_id, link, datetime.now().isoformat()))
        await db.commit()


async def get_pending_chats() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM chat_requests WHERE status='pending' ORDER BY created_at DESC")
        return [dict(r) for r in await cursor.fetchall()]


async def get_monitored_chats() -> list:
    """Одобренные чаты для парсинга"""
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM chat_requests WHERE status='approved' ORDER BY created_at DESC"
        )
        return [dict(r) for r in await cursor.fetchall()]


async def approve_chat(chat_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE chat_requests SET status='approved' WHERE id=?", (chat_id,))
        await db.commit()


async def reject_chat(chat_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE chat_requests SET status='rejected' WHERE id=?", (chat_id,))
        await db.commit()


async def get_user_stats(user_id: int) -> dict:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM pricelist WHERE user_id=?", (user_id,))
        pricelist_items = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM templates WHERE user_id=?", (user_id,))
        templates = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM blacklist WHERE user_id=?", (user_id,))
        blocked = (await cursor.fetchone())[0]
        return {"pricelist_items": pricelist_items, "templates": templates, "blocked": blocked}


async def get_categories_tree() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM categories ORDER BY sort_order, name")
        return [dict(r) for r in await cursor.fetchall()]


async def get_category(cat_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM categories WHERE id=?", (cat_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def add_category(parent_id: int, name: str, approved: int = 1) -> int:
    slug = name.lower().replace(" ", "_")
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("""
            INSERT INTO categories (parent_id, name, slug, approved) VALUES (?, ?, ?, ?)
        """, (parent_id, name, slug, approved))
        await db.commit()
        return cursor.lastrowid


async def approve_category(cat_id: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE categories SET approved=1 WHERE id=?", (cat_id,))
        await db.commit()


async def get_pending_categories() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM categories WHERE approved=0")
        return [dict(r) for r in await cursor.fetchall()]


async def build_breadcrumbs(cat_id: int) -> str:
    parts = []
    current_id = cat_id
    for _ in range(10):
        cat = await get_category(current_id)
        if not cat:
            break
        parts.insert(0, cat["name"])
        if cat["parent_id"] == 0:
            break
        current_id = cat["parent_id"]
    return " → ".join(parts)


async def match_pricelist(user_id: int, brand: str, product: str, model: str) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        conditions = ["user_id=?"]
        params: list = [user_id]
        if brand:
            conditions.append("LOWER(brand)=LOWER(?)")
            params.append(brand)
        if product:
            conditions.append("LOWER(product)=LOWER(?)")
            params.append(product)
        if model:
            conditions.append("LOWER(model)=LOWER(?)")
            params.append(model)
        where = " AND ".join(conditions)
        cursor = await db.execute(f"SELECT * FROM pricelist WHERE {where}", params)
        return [dict(r) for r in await cursor.fetchall()]


async def get_all_radar_users() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM radar_settings WHERE status='active'")
        return [_parse_radar_row(dict(r)) for r in await cursor.fetchall()]


async def cleanup_old_data():
    """Удаляет листинги старше 30 дней"""
    async with aiosqlite.connect(DB) as db:
        cutoff = (datetime.now() - timedelta(days=30)).isoformat()
        await db.execute("DELETE FROM listings WHERE created_at<?", (cutoff,))
        await db.execute("DELETE FROM admin_log WHERE created_at<?", (cutoff,))
        await db.commit()


async def save_admin_log(chat_id: int, chat_title: str, text_preview: str,
                         msg_type: str, passed_filter: int):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT INTO admin_log (chat_id, chat_title, text_preview, msg_type, passed_filter, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, chat_title, text_preview[:50], msg_type, passed_filter,
             datetime.now().isoformat())
        )
        await db.commit()


async def get_admin_stats_hour() -> dict:
    async with aiosqlite.connect(DB) as db:
        since = (datetime.now() - timedelta(hours=1)).isoformat()
        cursor = await db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE created_at>?", (since,)
        )
        total = (await cursor.fetchone())[0]
        cursor = await db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE passed_filter=1 AND created_at>?", (since,)
        )
        passed = (await cursor.fetchone())[0]
        cursor = await db.execute(
            "SELECT chat_title, chat_id, COUNT(*) as cnt FROM admin_log"
            " WHERE created_at>? GROUP BY chat_id ORDER BY cnt DESC",
            (since,)
        )
        chats = [{"title": r[0] or str(r[1]), "chat_id": r[1], "cnt": r[2]}
                 for r in await cursor.fetchall()]
        return {"total": total, "passed": passed, "rejected": total - passed, "chats": chats}


async def get_admin_log_recent(limit: int = 20) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM admin_log ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in await cursor.fetchall()]


# ============================================================
# PARSER MODULE TABLES & CRUD
# ============================================================

async def init_parser_tables():
    async with aiosqlite.connect(DB) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS parser_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER UNIQUE,
            chat_title TEXT,
            chat_username TEXT DEFAULT '',
            source_type TEXT DEFAULT 'new',
            filter_brands TEXT DEFAULT '[]',
            filter_categories TEXT DEFAULT '[]',
            filter_keywords TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS parser_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL,
            sku_display TEXT DEFAULT '',
            brand TEXT DEFAULT '',
            product TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            category TEXT DEFAULT '',
            flags TEXT DEFAULT '',
            supplier_price INTEGER DEFAULT 0,
            our_price INTEGER DEFAULT 0,
            photo TEXT DEFAULT '',
            supplier TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(sku, flags)
        );
        CREATE TABLE IF NOT EXISTS parser_markup_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_type TEXT NOT NULL,
            key_name TEXT NOT NULL,
            markup INTEGER DEFAULT 0,
            price_min INTEGER DEFAULT 0,
            price_max INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS parser_export_settings (
            export_type TEXT PRIMARY KEY,
            sheet_id TEXT DEFAULT '',
            categories TEXT DEFAULT '[]',
            brands TEXT DEFAULT '[]',
            products TEXT DEFAULT '[]',
            schedule_enabled INTEGER DEFAULT 0,
            schedule_time TEXT DEFAULT '10:00',
            last_export TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS parser_message_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id INTEGER,
            chat_id INTEGER NOT NULL,
            message_id INTEGER NOT NULL,
            label TEXT DEFAULT '',
            last_content_hash TEXT DEFAULT '',
            last_parsed_at TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(chat_id, message_id)
        );
        """)
        # Migration: add sku_display if not exists
        try:
            await db.execute("ALTER TABLE parser_items ADD COLUMN sku_display TEXT DEFAULT ''")
            await db.commit()
        except Exception:
            pass



async def bulk_update_parser_sources_activity(active_ids: list):
    import logging
    logger = logging.getLogger(__name__)
    async with aiosqlite.connect(DB) as db:
        await db.execute("UPDATE parser_sources SET is_active=0")
        if active_ids:
            ids = tuple(int(i) for i in active_ids)
            placeholders = ','.join('?' * len(ids))
            logger.info(f"[DB] bulk_update: setting active_ids={ids}")
            await db.execute(f"UPDATE parser_sources SET is_active=1 WHERE chat_id IN ({placeholders})", ids)
        await db.commit()
        logger.info("[DB] bulk_update: committed")

async def get_parser_sources() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM parser_sources ORDER BY added_at DESC"
        )
        return [dict(r) for r in await cursor.fetchall()]


async def add_parser_source(chat_id: int, chat_title: str, chat_username: str = '', source_type: str = 'new') -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "INSERT OR IGNORE INTO parser_sources (chat_id, chat_title, chat_username, source_type) VALUES (?, ?, ?, ?)",
                (chat_id, chat_title, chat_username, source_type)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def update_parser_source(chat_id: int, chat_title: str, chat_username: str) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "UPDATE parser_sources SET chat_title=?, chat_username=? WHERE chat_id=?",
                (chat_title, chat_username, chat_id)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def update_source_filter(chat_id: int, filter_brands: list, filter_categories: list, filter_keywords: str) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "UPDATE parser_sources SET filter_brands=?, filter_categories=?, filter_keywords=? WHERE chat_id=?",
                (json.dumps(filter_brands, ensure_ascii=False),
                 json.dumps(filter_categories, ensure_ascii=False),
                 filter_keywords, chat_id)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def get_links_by_source(source_chat_id: int, include_inactive: bool = False) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        src = await (await db.execute("SELECT id FROM parser_sources WHERE chat_id=?", (source_chat_id,))).fetchone()
        if not src:
            return []
        if include_inactive:
            query = "SELECT * FROM parser_message_links WHERE source_id=? ORDER BY added_at DESC"
        else:
            query = "SELECT * FROM parser_message_links WHERE source_id=? AND is_active=1 ORDER BY added_at DESC"
        cursor = await db.execute(query, (src['id'],))
        return [dict(r) for r in await cursor.fetchall()]


async def add_link_to_source(source_chat_id: int, chat_id: int, message_id: int, label: str = '') -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            src = await (await db.execute("SELECT id FROM parser_sources WHERE chat_id=?", (source_chat_id,))).fetchone()
            source_id = src[0] if src else None
            await db.execute(
                "INSERT OR IGNORE INTO parser_message_links (source_id, chat_id, message_id, label) VALUES (?, ?, ?, ?)",
                (source_id, chat_id, message_id, label)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def remove_parser_source(chat_id: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_sources WHERE chat_id=?", (chat_id,))
            await db.commit()
        return True
    except Exception:
        return False


async def toggle_parser_source(chat_id: int, is_active: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "UPDATE parser_sources SET is_active=? WHERE chat_id=?",
                (is_active, chat_id)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def get_parser_message_links() -> list:
    """Return ALL links (active + inactive) for UI display with checkboxes."""
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM parser_message_links ORDER BY added_at DESC"
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def add_parser_message_link(chat_id: int, message_id: int, label: str = "") -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "INSERT OR IGNORE INTO parser_message_links (chat_id, message_id, label) VALUES (?, ?, ?)",
                (chat_id, message_id, label)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def delete_parser_message_link(link_id: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_message_links WHERE id=?", (link_id,))
            await db.commit()
        return True
    except Exception:
        return False


async def update_parser_message_link_hash(link_id: int, content_hash: str) -> None:
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "UPDATE parser_message_links SET last_content_hash=?, last_parsed_at=CURRENT_TIMESTAMP WHERE id=?",
            (content_hash, link_id)
        )
        await db.commit()


async def toggle_parser_link_active(link_id: int, is_active: bool) -> bool:
    """Enable/disable a specific message link for parsing."""
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "UPDATE parser_message_links SET is_active=? WHERE id=?",
                (1 if is_active else 0, link_id)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def is_parser_source(chat_id: int) -> bool:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "SELECT 1 FROM parser_sources WHERE chat_id=? AND is_active=1", (chat_id,)
        )
        return await cursor.fetchone() is not None


async def get_parser_source(chat_id: int) -> dict | None:
    """Return full source row (with filter fields) or None."""
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM parser_sources WHERE chat_id=? AND is_active=1", (chat_id,)
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def upsert_parser_item(sku: str, brand: str, product: str, full_name: str,
                              category: str, flags: str, supplier_price: int,
                              our_price: int, supplier: str, sku_display: str = '') -> bool:
    """Insert or update parser item. Keeps lowest price only."""
    try:
        async with aiosqlite.connect(DB) as db:
            # Check if exists
            cursor = await db.execute(
                "SELECT id, supplier_price, our_price FROM parser_items WHERE sku=? AND flags=?",
                (sku, flags)
            )
            existing = await cursor.fetchone()
            now = datetime.now().isoformat()
            if existing:
                existing_supplier = existing[1] or 0
                existing_our = existing[2] or 0
                # Determine if new price is lower
                should_update = False
                if supplier_price > 0:
                    should_update = (existing_supplier == 0 or supplier_price < existing_supplier)
                elif our_price > 0:
                    # No supplier_price — compare by our_price
                    should_update = (existing_our == 0 or our_price < existing_our)
                if should_update:
                    await db.execute(
                        """UPDATE parser_items SET sku_display=?, brand=?, product=?, full_name=?, category=?,
                           supplier_price=?, our_price=?, supplier=?, updated_at=?
                           WHERE sku=? AND flags=?""",
                        (sku_display, brand, product, full_name, category, supplier_price, our_price,
                         supplier, now, sku, flags)
                    )
                    await db.commit()
                    return True
                return False
            else:
                await db.execute(
                    """INSERT INTO parser_items (sku, sku_display, brand, product, full_name, category, flags,
                       supplier_price, our_price, supplier, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (sku, sku_display, brand, product, full_name, category, flags,
                     supplier_price, our_price, supplier, now)
                )
                await db.commit()
                return True
    except Exception:
        return False


async def get_parser_items(category: str = None, brand: str = None) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        conditions = []
        params = []
        if category:
            conditions.append("category=?")
            params.append(category)
        if brand:
            conditions.append("brand=?")
            params.append(brand)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        cursor = await db.execute(
            f"SELECT * FROM parser_items {where} ORDER BY brand, full_name",
            params
        )
        return [dict(r) for r in await cursor.fetchall()]


async def get_parser_rounding_rules() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM parser_rounding_rules ORDER BY price_min")
        return [dict(r) for r in await cursor.fetchall()]


async def add_parser_rounding_rule(price_min: int, price_max: int, margin: int, round_to: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "INSERT INTO parser_rounding_rules (price_min, price_max, margin, round_to) VALUES (?, ?, ?, ?)",
                (price_min, price_max, margin, round_to)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def delete_parser_rounding_rule(rule_id: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_rounding_rules WHERE id=?", (rule_id,))
            await db.commit()
        return True
    except Exception:
        return False


async def clear_parser_items() -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_items")
            await db.commit()
        return True
    except Exception:
        return False


async def clear_manual_parser_items() -> int:
    """Delete all parser_items with supplier='manual'. Returns count deleted."""
    try:
        async with aiosqlite.connect(DB) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM parser_items WHERE supplier='manual'")
            row = await cursor.fetchone()
            count = row[0] if row else 0
            await db.execute("DELETE FROM parser_items WHERE supplier='manual'")
            await db.commit()
        return count
    except Exception:
        return 0


async def get_parser_markup_rules() -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM parser_markup_rules ORDER BY rule_type, id"
        )
        return [dict(r) for r in await cursor.fetchall()]


async def add_markup_rule(rule_type: str, key_name: str, markup: int,
                           price_min: int = 0, price_max: int = 0) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            """INSERT INTO parser_markup_rules (rule_type, key_name, markup, price_min, price_max)
               VALUES (?, ?, ?, ?, ?)""",
            (rule_type, key_name, markup, price_min, price_max)
        )
        await db.commit()
        return cursor.lastrowid


async def delete_markup_rule(rule_id: int) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_markup_rules WHERE id=?", (rule_id,))
            await db.commit()
        return True
    except Exception:
        return False


async def clear_parser_markup_rules() -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute("DELETE FROM parser_markup_rules")
            await db.commit()
        return True
    except Exception:
        return False


async def get_export_settings(export_type: str) -> dict:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM parser_export_settings WHERE export_type=?", (export_type,)
        )
        row = await cursor.fetchone()
        if row:
            d = dict(row)
            for field in ('categories', 'brands', 'products'):
                val = d.get(field, '[]')
                try:
                    d[field] = json.loads(val) if isinstance(val, str) else (val or [])
                except Exception:
                    d[field] = []
            return d
        return {
            'export_type': export_type,
            'sheet_id': '',
            'categories': [],
            'brands': [],
            'products': [],
            'schedule_enabled': 0,
            'schedule_time': '10:00',
            'last_export': '',
        }


async def save_export_settings(export_type: str, sheet_id: str, categories: list,
                                brands: list, products: list, schedule_enabled: int,
                                schedule_time: str) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                """INSERT INTO parser_export_settings
                   (export_type, sheet_id, categories, brands, products, schedule_enabled, schedule_time)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(export_type) DO UPDATE SET
                   sheet_id=excluded.sheet_id, categories=excluded.categories,
                   brands=excluded.brands, products=excluded.products,
                   schedule_enabled=excluded.schedule_enabled,
                   schedule_time=excluded.schedule_time""",
                (export_type, sheet_id, json.dumps(categories), json.dumps(brands),
                 json.dumps(products), schedule_enabled, schedule_time)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def update_export_last_run(export_type: str) -> bool:
    try:
        async with aiosqlite.connect(DB) as db:
            await db.execute(
                "UPDATE parser_export_settings SET last_export=? WHERE export_type=?",
                (datetime.now().isoformat(), export_type)
            )
            await db.commit()
        return True
    except Exception:
        return False


async def get_parser_stats() -> dict:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM parser_items")
        total_items = (await cursor.fetchone())[0]
        cursor = await db.execute("SELECT COUNT(*) FROM parser_sources WHERE is_active=1")
        sources_count = (await cursor.fetchone())[0]
        cursor = await db.execute(
            "SELECT MAX(updated_at) FROM parser_items"
        )
        row = await cursor.fetchone()
        last_update = row[0] if row and row[0] else None
        # Format the timestamp nicely if present
        if last_update:
            try:
                dt = datetime.fromisoformat(last_update)
                last_update = dt.strftime('%d.%m.%Y %H:%M')
            except Exception:
                pass
        return {
            'total_items': total_items,
            'sources_count': sources_count,
            'last_update': last_update,
        }


# ============================================================
# ПОДПИСКИ
# ============================================================

async def init_subscription_tables():
    async with aiosqlite.connect(DB) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plan TEXT NOT NULL,
            stars INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            payment_id TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_sub_user ON subscriptions(user_id);
        """)
        await db.commit()


async def get_active_subscription(user_id: int) -> dict | None:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM subscriptions WHERE user_id=? AND expires_at > ? ORDER BY expires_at DESC LIMIT 1",
            (user_id, datetime.now().isoformat())
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def save_subscription(user_id: int, plan: str, stars: int, payment_id: str = '') -> bool:
    now = datetime.now()
    expires = now + timedelta(days=30)
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT INTO subscriptions (user_id, plan, stars, started_at, expires_at, payment_id) VALUES (?,?,?,?,?,?)",
            (user_id, plan, stars, now.isoformat(), expires.isoformat(), payment_id)
        )
        # Update users.plan field
        await db.execute("UPDATE users SET plan=? WHERE user_id=?", (plan, user_id))
        await db.commit()
    return True


# ============================================================
# МОДУЛЬ ЗАПРОСЫ
# ============================================================

async def init_requests_tables():
    async with aiosqlite.connect(DB) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS saved_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT DEFAULT '',
            items_json TEXT DEFAULT '[]',
            text TEXT DEFAULT '',
            chats_json TEXT DEFAULT '[]',
            created_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS request_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            brand TEXT DEFAULT '',
            product TEXT DEFAULT '',
            model TEXT DEFAULT '',
            storage TEXT DEFAULT '',
            used_at TEXT DEFAULT ''
        );
        """)
        await db.commit()


async def get_saved_requests(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM saved_requests WHERE user_id=? ORDER BY created_at DESC",
            (user_id,)
        )
        rows = await cursor.fetchall()
        result = []
        for row in rows:
            r = dict(row)
            r['items'] = json.loads(r.get('items_json', '[]'))
            r['chats'] = json.loads(r.get('chats_json', '[]'))
            result.append(r)
        return result


async def save_request(user_id: int, name: str, items: list, text: str, chats: list) -> int:
    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "INSERT INTO saved_requests (user_id, name, items_json, text, chats_json, created_at) VALUES (?,?,?,?,?,?)",
            (user_id, name, json.dumps(items, ensure_ascii=False),
             text, json.dumps(chats, ensure_ascii=False), datetime.now().isoformat())
        )
        await db.commit()
        return cursor.lastrowid


async def update_request(req_id: int, user_id: int, name: str, items: list, text: str, chats: list) -> bool:
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "UPDATE saved_requests SET name=?, items_json=?, text=?, chats_json=? WHERE id=? AND user_id=?",
            (name, json.dumps(items, ensure_ascii=False),
             text, json.dumps(chats, ensure_ascii=False), req_id, user_id)
        )
        await db.commit()
    return True


async def delete_request(req_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(DB) as db:
        await db.execute("DELETE FROM saved_requests WHERE id=? AND user_id=?", (req_id, user_id))
        await db.commit()
    return True


async def add_request_history(user_id: int, brand: str, product: str, model: str, storage: str):
    async with aiosqlite.connect(DB) as db:
        # Keep only last 200 entries per user
        await db.execute(
            "INSERT INTO request_history (user_id, brand, product, model, storage, used_at) VALUES (?,?,?,?,?,?)",
            (user_id, brand, product, model, storage, datetime.now().isoformat())
        )
        # Trim old entries
        await db.execute(
            """DELETE FROM request_history WHERE id IN (
                SELECT id FROM request_history WHERE user_id=?
                ORDER BY used_at DESC LIMIT -1 OFFSET 200
            )""",
            (user_id,)
        )
        await db.commit()


async def get_request_history(user_id: int) -> list:
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """SELECT DISTINCT brand, product, model, storage FROM request_history
               WHERE user_id=? ORDER BY MAX(used_at) DESC LIMIT 100""",
            (user_id,)
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]
