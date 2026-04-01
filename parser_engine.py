# ===== UNIVERSAL PARSER ENGINE V5.0 =====
# Принцип: берём текст КАК ЕСТЬ из строки, не придумываем.
# Словарь — только для определения бренда/категории.

import re
from dictionaries import BRANDS, COLORS

# ─── ФИЛЬТРЫ ─────────────────────────────────────────────────
_SERVICE_RE = re.compile(
    r'(гаранти|🛡|🛍|получите\s+дополнительн|чехлы\s|чехол\s|pitaka|'
    r'\bмесяц\b|\bмесяцев\b|click\*)',
    re.IGNORECASE
)
_SPARE_RE = re.compile(
    r'(\bбокс\b|\bbox\b|левое\s*ухо|правое\s*ухо|уценка|потертост|б/?у\b|восстановлен)',
    re.IGNORECASE
)
_BULK_RE = re.compile(r'^\s*(от|from)\s+\d+\s*[-–—]', re.IGNORECASE)
_INFO_RE = re.compile(
    r'(в\s+зависимости|только\s+eSIM|eSIM\s*\+\s*физ|только\s+физ|'
    r'сюда\s+относят|материковом|во\s+всех\s+странах|china\s+unicom|'
    r'в\s+пути|ожидаем\s+поступ|означает|хорошее\s+предлож|'
    r'актив\w*\s+с\s+магаз|предактив|'
    r'📱\s*(только|eSIM|Dual)|🚩|🚘\s*[-–—])',
    re.IGNORECASE
)


# ─── ЦЕНА ─────────────────────────────────────────────────────
def _extract_price(line: str):
    """Ищет цену. Возвращает (name, price, tail) или None."""
    matches = list(re.finditer(r'(?:[-–—]|\s+)(\d{1,3}[.\s\xa0]?\d{3})(?!\d)', line))
    for m in reversed(matches):
        val = int(m.group(1).replace('.', '').replace(' ', '').replace('\xa0', ''))
        if 500 <= val <= 2_000_000 and not (2020 <= val <= 2030):
            return line[:m.start()].strip(), val, line[m.end():]
    return None


# ─── БРЕНД ────────────────────────────────────────────────────
def _detect_brand(text_lower: str):
    """Возвр. (brand, category) или (None, None)."""
    best, best_len, best_cat = None, 0, None
    for b_name, b_data in BRANDS.items():
        # Сначала ищем по алиасу самого бренда
        for a in b_data.get("aliases", []):
            if a.lower() in text_lower and len(a) > best_len:
                best, best_len = b_name, len(a)
                # Ищем категорию
                for p_data in b_data["products"].values():
                    for pa in p_data["aliases"]:
                        if len(pa) > 2 and pa.lower() in text_lower:
                            best_cat = p_data.get("category")
                            break
                    if best_cat: break

                # Явный фикс для игр PlayStation: если есть название игры, это Игры, а не консоль "ps5"
                if best == "Sony" and best_cat == "Консоли":
                    games_data = b_data["products"].get("PlayStation Games")
                    if games_data:
                        for m_aliases in games_data.get("models", {}).values():
                            for ma in m_aliases:
                                if len(ma) > 3 and ma.lower() in text_lower:
                                    best_cat = games_data.get("category")
                                    return best, best_cat

        # Если бренд явно не написан, но есть продукт этого бренда (например, AirPods)
        if not best:
            for p_data in b_data["products"].values():
                for pa in p_data["aliases"]:
                    if len(pa) > 2 and pa.lower() in text_lower:
                        return b_name, p_data.get("category")
                        
    return best, best_cat


def _has_product_keyword(text_lower: str) -> bool:
    """Есть ли в тексте известное ключевое слово продукта/бренда?"""
    for b_data in BRANDS.values():
        for a in b_data.get("aliases", []):
            if len(a) > 2 and a.lower() in text_lower:
                return True
        for p_data in b_data["products"].values():
            for a in p_data["aliases"]:
                if len(a) > 2 and a.lower() in text_lower:
                    return True
    return False


def _extract_flags(text: str) -> str:
    """Первый emoji-флаг из строки → 'US'. Один товар = один регион."""
    from parser_module import FLAG_MAP
    for emoji, code in FLAG_MAP.items():
        if emoji in text:
            return code
    return ''


def _detect_color(text_lower: str) -> str:
    for name, aliases in COLORS.items():
        for a in aliases:
            if a.lower() in text_lower:
                return name
    return ""


def _detect_storage(text_lower: str) -> str:
    m = re.search(r'\b(\d{2,4})\s?(?:gb|гб)\b', text_lower)
    if m: return m.group(1) + "GB"
    m = re.search(r'\b(\d{1,2})\s?(?:tb|тб)\b', text_lower)
    if m: return m.group(1) + "TB"
    m = re.search(r'\b(64|128|256|512)\b', text_lower)
    if m: return m.group(1) + "GB"
    m = re.search(r'\b([1-4])\s?tb\b', text_lower)
    if m: return m.group(1) + "TB"
    return ""


# ─── ЧИСТКА ИМЕНИ ─────────────────────────────────────────────
def _clean_name(raw: str) -> str:
    """Убираем только мусор-emoji и шум, НЕ трогаем eSIM/SIM/цвета."""
    n = raw
    n = re.sub(r'[📸🎧🔌✏️⌨️🔘💻📱🎮🖥🆕🔥🛒🛍✅❌⚡️🏷💰🎁⭐️🌟💎🩵💜🤍🖤🚗🚘🚩]', '', n)
    n = re.sub(r'[\U0001F1E0-\U0001F1FF]{2}', '', n)       # emoji-флаги
    n = re.sub(r'\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b', '', n) # даты
    n = re.sub(r'\b(новинка|new)\b', '', n, flags=re.IGNORECASE)
    n = re.sub(r'\bактив\b', '', n, flags=re.IGNORECASE)
    n = re.sub(r'click\*?', '', n, flags=re.IGNORECASE)
    # Форматируем объём памяти (добавляем GB/TB если нужно и переводим в нужный регистр)
    n = re.sub(r'\b(64|128|256|512)\b(?!\s*(?:gb|гб|tb|тб))', r'\1GB', n, flags=re.IGNORECASE)
    n = re.sub(r'\b(64|128|256|512)\s*(?:gb|гб)\b', r'\1GB', n, flags=re.IGNORECASE)
    n = re.sub(r'\b([1-4])\s*(?:tb|тб)\b', r'\1TB', n, flags=re.IGNORECASE)
    n = re.sub(r'(?i)\(\s*все цвета\s*\)', '', n)
    n = re.sub(r'(?i)\bNEW\b', '', n)
    n = re.sub(r'(?i)\(\s*\d+\s*(шт|микрофона?)\s*\)', '', n)
    
    # Яндекс Станции (очистка лишних слов и перевод цветов на русский)
    if 'яндекс' in n.lower():
        n = re.sub(r'(?i)Яндекс Станция Станция', 'Яндекс Станция', n)
        n = re.sub(r'(?i),\s*\d+Вт', '', n)
        n = re.sub(r'(?i)\s*с голосовым помощником Алиса( на YaGPT)?( Zigbee)?', '', n)
        n = re.sub(r'(?i)\s*Zigbee', '', n)
        n = re.sub(r'(?i)\bBlack\b', 'Черный', n)
        n = re.sub(r'(?i)\bWhite\b', 'Белый', n)
        n = re.sub(r'(?i)\bBlue\b', 'Синий', n)
        n = re.sub(r'(?i)\bRed\b', 'Красный', n)
        n = re.sub(r'(?i)\bGrey\b|\bGray\b', 'Серый', n)
        n = re.sub(r'(?i)\bGreen\b', 'Зеленый', n)
        n = re.sub(r'(?i)\bOrange\b', 'Оранжевый', n)
        n = re.sub(r'(?i)\bPink\b', 'Розовый', n)
        n = re.sub(r'(?i)\bViolet\b|\bPurple\b', 'Фиолетовый', n)
        n = re.sub(r'(?i)\bTurquoise\b|\bTurquose\b', 'Бирюзовый', n)
        n = re.sub(r'(?i)\bBeige\b', 'Бежевый', n)
    
    n = re.sub(r'(?i)горчичный', 'Mustard', n)
    
    n = re.sub(r'\s+', ' ', n).strip(' -–—:=→.*\t')
    return n


def _normalize_via_dict(name: str) -> str:
    """Нормализует короткие/невнятные имена через словарь.
    '20w' → 'Power Adapter 20W', но 'iPhone Air 256 Blue' остаётся как есть."""
    name_lower = name.lower().strip()
    best_product = None
    best_len = 0
    for b_data in BRANDS.values():
        for p_name, p_data in b_data["products"].items():
            # Проверям алиасы продукта
            for alias in p_data.get("aliases", []):
                al = alias.lower()
                if al in name_lower and len(al) > best_len:
                    best_product = p_name
                    best_len = len(al)
            # Проверяем алиасы моделей
            for m_name, m_aliases in p_data.get("models", {}).items():
                for alias in m_aliases:
                    al = alias.lower()
                    if al in name_lower and len(al) > best_len:
                        best_product = f"{p_name} {m_name}"
                        best_len = len(al)
    # Заменяем только короткие невнятные имена (длина < 10 символов)
    if best_product and len(name.strip()) < 10 and best_len >= 2:
        return best_product
    return name

def _format_sim_type(sim_raw: str) -> str:
    """Очищает и красиво форматирует тип SIM карты для хвоста названия."""
    if not sim_raw:
        return ""
    sim_lower = sim_raw.lower()
    # Заменяем русскую 'е' на английскую 'e', чтобы упростить проверки
    sim_lower = sim_lower.replace('е', 'e')
    
    if '1' in sim_lower and 'e' in sim_lower and 'sim' in sim_lower:
        return 'SIM + eSIM'
    if 'dual' in sim_lower or '2' in sim_lower and 'sim' in sim_lower:
        return 'Dual SIM'
    if 'e' in sim_lower and 'sim' in sim_lower:
        return 'eSIM'
    if 'sim' in sim_lower:
        return 'SIM'
    return ""


def _apply_context(name: str, ctx_prefix: str) -> str:
    """Добавляем контекст-префикс к названию если его там нет."""
    if not ctx_prefix or not name:
        return name
    # Ищем основное ключевое слово из контекста (первое значимое слово >2 символов)
    ctx_words = [w for w in ctx_prefix.split() if len(w) > 2]
    if not ctx_words:
        return name
    main_keyword = ctx_words[0]  # напр. "iPhone" из "iPhone 17 Pro"
    if main_keyword.lower() not in name.lower():
        return f"{main_keyword} {name}"
    return name


# ─── ОСНОВНОЙ ПАРСЕР ──────────────────────────────────────────
def parse_pricelist(text: str) -> list:
    items = []
    ctx_prefix = ""    # "iPhone Air", "iPhone 17 Pro" — ключевые слова продукта
    ctx_brand = ""
    ctx_category = ""

    for raw in text.split('\n'):
        line = raw.strip()
        if not line or len(line) < 3:
            continue

        # Фильтры
        if _SERVICE_RE.search(line): continue
        if _SPARE_RE.search(line.lower()): continue
        if _BULK_RE.search(line): continue
        if _INFO_RE.search(line): continue

        # Извлечение цены
        parsed = _extract_price(line)

        if parsed is None:
            # Заголовок (без цены)
            cleaned = _clean_name(line)
            if cleaned and len(cleaned) > 1:
                brand, cat = _detect_brand(cleaned.lower())
                if brand:
                    ctx_brand = brand
                if cat:
                    ctx_category = cat
                # Обновляем prefix только если нашли ключевое слово продукта
                if _has_product_keyword(cleaned.lower()):
                    ctx_prefix = cleaned
            continue

        name_raw, price, tail = parsed

        # Чистим название
        name_clean = _clean_name(name_raw)
        if not name_clean or len(name_clean) < 2:
            continue

        # Нормализуем короткие обрывки до применения контекста (20w → Power Adapter)
        name_clean = _normalize_via_dict(name_clean)

        # Применяем контекст: если нет ключевого названия продукта — добавляем из заголовка
        if not _has_product_keyword(name_clean.lower()):
            name_clean = _apply_context(name_clean, ctx_prefix)

        # Вычисляем финальный бренд и категорию
        brand, cat = _detect_brand(name_clean.lower())
        if not brand:
            brand = ctx_brand
        if not cat:
            cat = ctx_category
        if not brand:
            continue

        # Ищем eSIM/SIM и в очищенном хвосте, и в самом названии!
        sim_info = ""
        sim_match = re.search(r'(e[\s-]?sim|esim|е\s*sim|\d*\s*sim\s*\+\s*e?\s*sim|2\s*sim|dual\s*sim|2sim)',
                              name_raw + " " + tail, re.IGNORECASE)
        if sim_match:
            sim_info = sim_match.group(0).strip()
        paren_sim = re.search(r'\(([^)]*sim[^)]*)\)', name_raw + " " + tail, re.IGNORECASE)
        if paren_sim:
            sim_info = paren_sim.group(1).strip()

        formatted_sim = _format_sim_type(sim_info)
        
        extracted_flag = _extract_flags(line)
        # Если SIM-карта не указана поставщиком, восстанавливаем из флага
        if not formatted_sim and extracted_flag:
            from dictionaries import get_iphone_sim_type, get_samsung_sim_type
            brand_lower = (brand or '').lower()
            if brand_lower == 'apple' and 'iphone' in name_clean.lower():
                formatted_sim = get_iphone_sim_type(name_clean, extracted_flag)
            elif brand_lower == 'samsung' and any(x in name_clean.lower() for x in ['galaxy s', 'galaxy z']):
                formatted_sim = get_samsung_sim_type(name_clean, extracted_flag)

        # Убираем любые старые упоминания SIM из названия, чтобы не задваивалось
        name_clean = re.sub(r'(?i)(?:e[\s-]?sim|esim|е\s*sim|\d*\s*sim\s*\+\s*e?\s*sim|2\s*sim|dual\s*sim|\(\s*1\s*sim\s*\+\s*e\s*sim\s*\)|\(\s*esim\s*\)|\(\s*2\s*sim\s*\))', '', name_clean).strip()
        
        if formatted_sim and formatted_sim.lower() not in name_clean.lower():
            name_clean = f"{name_clean} {formatted_sim}".strip()
            name_clean = re.sub(r'\s+', ' ', name_clean)

        items.append({
            "brand": brand,
            "product": name_clean,
            "model": "",
            "storage": _detect_storage(name_clean.lower()),
            "color": _detect_color(name_clean.lower()),
            "connectivity": "",
            "flags": extracted_flag,
            "price": price,
            "category": cat or "Остальное",
        })

    return items


def parse_message(text: str) -> dict:
    items = parse_pricelist(text)
    return items[0] if items else {}
