"""
ИИ-нормализатор товаров (Gemini). Работает для ВСЕХ брендов и категорий
единообразно — без ручных правил под каждую линейку.

На вход — сырое название от поставщика. На выход — структура:
  {valid, category, brand, product, variant, is_accessory, in_stock, reason}

Кэш в БД (parser_norm_cache): каждое уникальное название нормализуется ОДИН
раз, дальше бесплатно. Новые/изменившиеся названия дозаполняют кэш инкрементально.
"""
import asyncio
import json
import logging
import re

import google.generativeai as genai

from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

_model = None
_ready = False

# Разрешённые категории — модель обязана выбрать из этого списка
CATEGORIES = [
    "Телефоны", "Планшеты", "Ноутбуки", "Компьютеры", "Часы", "Наушники",
    "Акустика", "Телевизоры", "Консоли", "Игры", "Фототехника", "Дроны",
    "Видеокарты", "Процессоры", "Мониторы", "Периферия", "Аксессуары",
    "Умный дом", "Бытовая техника", "Климатическая техника", "Пылесосы",
    "Красота", "Электротранспорт", "Прочее",
]


def _setup():
    global _model, _ready
    if _ready:
        return
    if not GEMINI_API_KEY:
        logger.warning("[NORM] GEMINI_API_KEY не задан — ИИ-нормализатор отключён")
        return
    genai.configure(api_key=GEMINI_API_KEY)
    _model = genai.GenerativeModel(
        model_name="gemini-2.0-flash",
        generation_config={"temperature": 0, "max_output_tokens": 4000,
                           "response_mime_type": "application/json"},
    )
    _ready = True


_PROMPT = """Ты нормализатор карточек товаров для российского магазина электроники.
На вход — сырые названия из прайсов поставщиков (русский/английский, опечатки, эмодзи, мусор).
Верни JSON-массив, по объекту на каждое входное название, СТРОГО в том же порядке.

Поля каждого объекта:
- "i": индекс входа (число, как в списке)
- "valid": true если это реальный НОВЫЙ товар для продажи; false если мусор/заголовок/услуга/Б-У/восстановленный(CPO)/"под заказ"/"в пути"/непонятно
- "category": одна из [{cats}]
- "brand": бренд латиницей (Apple, Samsung, Sony, Xiaomi, Google, Dyson, ...) или ""
- "product": КАНОНИЧЕСКАЯ линейка товара для группировки в каталоге, БЕЗ памяти/цвета/SIM/страны.
    Примеры: "iPhone 17 Pro Max", "iPhone Air", "Galaxy S25 Ultra", "MacBook Air 13 M4",
    "iPad Pro 11 M4", "AirPods Pro 2", "Apple Watch Series 10", "PlayStation 5 Pro"
- "variant": отличия варианта (память, цвет, SIM), БЕЗ страны и флагов.
    Примеры: "256GB Blue eSIM", "512GB Black", "1TB Silver 2SIM". Если нет — ""
- "is_accessory": true для чехлов/кабелей/зарядок/стёкол/ремешков/переходников/подставок
- "in_stock": false если "под заказ"/"в пути"/предзаказ/ожидается
- "reason": если valid=false — коротко почему (по-русски)

Правила:
- Чехол/кабель/зарядка/стекло/ремешок → category="Аксессуары", is_accessory=true (даже если упомянут iPhone).
- MacBook → "Ноутбуки", iPad → "Планшеты", Apple Watch → "Часы", AirPods → "Наушники".
- Опечатки чини (Lavemder→Lavender). Эмодзи игнорируй.
- Несуществующие модели ("iPhone 16 Pro Max 2") → valid=false, reason="несуществующая модель".
- Обрезанные названия ("Blu+", "Sag+") → valid=false, reason="обрезанное название".

Входные названия:
{items}"""


async def _call_batch(names: list[str]) -> list[dict]:
    """Один вызов Gemini на пачку названий. Возвращает список результатов."""
    numbered = "\n".join(f"{i}. {n}" for i, n in enumerate(names))
    prompt = _PROMPT.format(cats=", ".join(CATEGORIES), items=numbered)
    resp = await asyncio.wait_for(
        asyncio.to_thread(_model.generate_content, prompt), timeout=40.0)
    raw = (resp.text or "").strip()
    try:
        data = json.loads(raw)
    except Exception:
        m = re.search(r'\[.*\]', raw, re.DOTALL)
        data = json.loads(m.group(0)) if m else []
    out = [None] * len(names)
    for obj in data:
        try:
            idx = int(obj.get("i"))
        except (TypeError, ValueError):
            continue
        if 0 <= idx < len(names):
            out[idx] = obj
    return out


async def normalize_names(names: list[str], batch: int = 25,
                          progress=None) -> dict[str, dict]:
    """Нормализует список названий (с кэшем в БД). Возвращает {raw_name: result}.
    Только НЕкэшированные названия уходят в Gemini."""
    _setup()
    from database import get_norm_cache, save_norm_cache

    result: dict[str, dict] = {}
    uniq = list(dict.fromkeys(n for n in names if n and n.strip()))
    cached = await get_norm_cache(uniq)
    result.update(cached)

    todo = [n for n in uniq if n not in cached]
    if not _ready or not todo:
        return result

    done = 0
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        try:
            res = await _call_batch(chunk)
        except Exception as e:
            logger.error(f"[NORM] batch error: {e}")
            res = [None] * len(chunk)
        to_save = {}
        for name, obj in zip(chunk, res):
            if obj is None:
                continue
            norm = {
                "valid": bool(obj.get("valid")),
                "category": obj.get("category") or "",
                "brand": obj.get("brand") or "",
                "product": obj.get("product") or "",
                "variant": obj.get("variant") or "",
                "is_accessory": bool(obj.get("is_accessory")),
                "in_stock": obj.get("in_stock", True),
                "reason": obj.get("reason") or "",
            }
            result[name] = norm
            to_save[name] = norm
        if to_save:
            await save_norm_cache(to_save)
        done += len(chunk)
        if progress:
            progress(done, len(todo))
        await asyncio.sleep(0.5)  # мягко к API
    return result
