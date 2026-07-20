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
# Товар НЕ в наличии (в пути / под заказ / ожидается) — в прайс не идёт
_TRANSIT_RE = re.compile(
    r'(🚗|🚘|🚚|🚛|✈️|🛫|🛬|📦|⏳|в\s+пути|ожидаетс\w+|предзаказ|'
    r'под\s+заказ|на\s+заказ|нет\s+в\s+налич)', re.IGNORECASE)
_INFO_RE = re.compile(
    r'(в\s+зависимости|только\s+eSIM|eSIM\s*\+\s*физ|только\s+физ|'
    r'сюда\s+относят|материковом|во\s+всех\s+странах|china\s+unicom|'
    r'в\s+пути|ожидаем\s+поступ|означает|хорошее\s+предлож|'
    r'актив\w*\s+с\s+магаз|предактив|'
    r'📱\s*(только|eSIM|Dual)|🚩|🚘\s*[-–—])',
    re.IGNORECASE
)
# Отбраковка: дефекты/скол/вмятина/лок/ASIS + объявления о работе + активированные
_REJECT_RE = re.compile(
    r'(дефект\s+короб|скол\s|вмятина|раскрыта\s+упак|мятая\s+кор|поцарапин|\bASIS\b|'
    r'\bлок\b|\blocked\b|заблокирован|\bicloud\b|\bпыль\b|'
    # Активированные / бу / обменка
    r'\bактив\b|\bактивир\w*|\bпредактив\w*|\bобменка\b|\bб/?\u0443\b|\bвосстановлен\w*|'
    # Объявления о работе / вакансии
    r'\bсклад\b|\bвахта\b|\bсмена\b|комплектовщ|\bоплата\b|'
    r'руб(?:лей|/)смен|подработка|сотрудник\.?\s+центр|курьер|'
    r'рабочая\s+групп|вакансия|трудоустрой|\bзаработок\b)',
    re.IGNORECASE
)


# ─── ЦЕНА ─────────────────────────────────────────────────────
def _strip_headers(name: str) -> str:
    """Удаляет эмодзи-заголовки и мусор из названия:
    «🍏🍏 APPLE 🍏🍏 17 pro» → «17 pro», «🔤🔤 Dreame» → «Dreame»."""
    s = name
    # Эмодзи (кроме флагов — они полезны) и заголовочные маркеры
    s = re.sub(r'[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F02F]', ' ', s)
    # Одиночное слово-заголовок бренда в начале, если после него ещё есть текст
    s = re.sub(r'(?i)^\s*(apple|эпл|эппл)\s+(?=\S)', '', s)
    return re.sub(r'\s+', ' ', s).strip()


def _fix_category_mismatch(brand, cat, name_clean, price, sim=""):
    """Исправляет/отбраковывает позиции с противоречивой классификацией.
    Кейсы: контекст-заголовок «AirPods»/«APPLE» приклеился к строке iPhone;
    эмодзи-заголовки в названии. Возвращает (brand, cat, name) или None."""
    # Чистим эмодзи-заголовки
    cleaned0 = _strip_headers(name_clean)
    if cleaned0 and cleaned0 != name_clean:
        name_clean = cleaned0
    low = name_clean.lower()

    has_storage = bool(re.search(r'\b(\d{2,4}\s*(gb|гб)|\d{1,2}\s*(tb|тб))\b', low))
    has_esim = 'esim' in low.replace(' ', '').replace('-', '') or bool(sim)
    # Сигнатура iPhone без слова «iphone»: «17 pro max», «16 pro», «15 plus», «17 air»
    iphone_sig = re.search(r'\b(1[0-9]|[89])\s*(pro\s*max|pro|plus|air|mini)\b', low)

    is_headphones = cat in ("Наушники",) or 'airpods' in low or 'наушник' in low

    # 1. iPhone под ложным заголовком AirPods (наушники не бывают с GB/eSIM)
    if is_headphones and (has_storage or has_esim or (iphone_sig and price and price > 25000)):
        if iphone_sig or has_storage:
            c = re.sub(r'(?i)^\s*(airpods|наушники)\s*\d*\s*', '', name_clean).strip()
            c = re.sub(r'(?i)\bairpods\b', '', c).strip()
            if iphone_sig and not re.search(r'(?i)\biphone\b', c):
                c = f"iPhone {c}".strip()
            c = re.sub(r'\s+', ' ', c)
            return ("Apple", "Телефоны", c) if len(c) >= 4 else None
        return None

    # 2. iPhone-сигнатура + память, но категория не распозналась (Остальное) —
    #    ставим верную категорию и добавляем «iPhone», если его нет
    if iphone_sig and has_storage and cat in ("Остальное", "", None):
        c = name_clean
        if not re.search(r'(?i)\biphone\b', c):
            c = f"iPhone {c}".strip()
        c = re.sub(r'\s+', ' ', c)
        return "Apple", "Телефоны", c

    return brand, cat, name_clean


def _extract_price(line: str):
    """Ищет цену. Возвращает (name, price, tail) или None."""
    matches = list(re.finditer(r'(?:[-–—]|\s+)(\d{1,3}[.\s\xa0]?\d{3})(?!\d)', line))
    for m in reversed(matches):
        val = int(m.group(1).replace('.', '').replace(' ', '').replace('\xa0', ''))
        if 500 <= val <= 2_000_000 and not (2020 <= val <= 2030):
            return line[:m.start()].strip(), val, line[m.end():]
    # Фолбэк: цена в тысячах — «... 🇺🇸 - 63» (=63000). Формат некоторых
    # поставщиков (Ваня&Таня): двузначная/трёхзначная цена после тире в
    # конце строки. Берём только если это явно конец строки-товара.
    km = re.search(r'[-–—]\s*(\d{2,3})\s*$', line.strip())
    if km:
        val = int(km.group(1)) * 1000
        if 10_000 <= val <= 990_000:
            return line[:km.start()].strip(), val, ''
    return None


# ─── БРЕНД ────────────────────────────────────────────────────
def _detect_brand(text_lower: str):
    """Возвр. (brand, category) или (None, None)."""
    best_brand, best_brand_len = None, 0
    best_cat, best_cat_len = None, 0

    for b_name, b_data in BRANDS.items():
        # Регистрация бренда по алиасу бренда
        for a in b_data.get("aliases", []):
            if len(a) > best_brand_len:
                if len(a) <= 3:
                    if re.search(r'\b' + re.escape(a.lower()) + r'\b', text_lower):
                        best_brand = b_name
                        best_brand_len = len(a)
                elif a.lower() in text_lower:
                    best_brand = b_name
                    best_brand_len = len(a)

        # Поиск лучшей категории (наибольшее совпадение по алиасу продукта)
        for p_name, p_data in b_data["products"].items():
            for pa in p_data["aliases"]:
                if len(pa) >= 2:
                    is_match = False
                    if len(pa) <= 3:
                        is_match = bool(re.search(r'\b' + re.escape(pa.lower()) + r'\b', text_lower))
                    else:
                        is_match = pa.lower() in text_lower
                        
                    if is_match and len(pa) > best_cat_len:
                        best_cat = p_data.get("category")
                        best_cat_len = len(pa)
                        # Если бренд не был найден по алиасу бренда, мы всё равно можем его определить по продукту
                        if not best_brand or len(pa) > best_brand_len:
                            best_brand = b_name

    # Явный фикс для игр PlayStation: если есть название игры, это Игры, а не консоль
    if best_brand == "Sony" and best_cat == "Консоли":
        games_data = BRANDS["Sony"]["products"].get("PlayStation Games")
        if games_data:
            for m_aliases in games_data.get("models", {}).values():
                for ma in m_aliases:
                    if len(ma) > 3 and ma.lower() in text_lower:
                        return best_brand, games_data.get("category")

    return best_brand, best_cat


def _has_product_keyword(text_lower: str) -> bool:
    """Есть ли в тексте известное ключевое слово продукта/бренда?"""
    for b_data in BRANDS.values():
        for a in b_data.get("aliases", []):
            if len(a) >= 2 and a.lower() in text_lower:
                return True
        for p_data in b_data["products"].values():
            for a in p_data["aliases"]:
                if len(a) >= 2 and a.lower() in text_lower:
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

def _strip_article(n: str) -> str:
    """Убираем мусорные артикулы и промо-текст (например, Garmin Артикул: 010-00)"""
    # 1. Убираем "Артикул: 010-00" везде
    n = re.sub(r'(?i)\s*артикул[:\s]*[a-z0-9\s-]+', ' ', n)
    # 2. Убираем рекламный текст после тире "— премиум AMOLED..."
    n = re.sub(r'(?i)\s*[-—]\s*[А-Яа-яЁё\s,]+(?:AMOLED|OLED|LCD|Gen|gen)?[А-Яа-яЁё\s,]*', ' ', n)
    # 3. Убираем голый артикул в конце " - 010-03198-01"
    n = re.sub(r'\s*[-—]\s*\d{3}-\d{5}-\d{2}\s*$', '', n)
    return re.sub(r'\s+', ' ', n).strip()


# ─── ЧИСТКА ИМЕНИ ─────────────────────────────────────────────
def _clean_name(raw: str) -> str:
    """Убираем только мусор-emoji и шум, НЕ трогаем eSIM/SIM/цвета."""
    n = raw.strip()
    # Жестко вырезаем любые скобки (чекбоксы) в самом начале строки: "[ ] iMac", "[x] iMac"
    n = re.sub(r'^\s*\[[^\]]*\]\s*', '', n)
    n = re.sub(r'[\U0001F1E0-\U0001F1FF]{2}', '', n)       # emoji-флаги (страна берётся отдельно)
    # Все прочие эмодзи/пиктограммы/стрелки (🔙, ↩, ➡ и т.п.) — мусор в названии
    n = re.sub(
        r'[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF'
        r'\U0001F1E6-\U0001F1FF\U0000FE00-\U0000FE0F\U00002190-\U000021FF\U00002300-\U000023FF]',
        '', n)
    # Служебные слова поставщиков
    n = re.sub(r'(?i)\bcustom\b', '', n)
    # Кириллические омоглифы в моделях: «М4»→«M4», «17Е»→«17E», «М2/M3/М4»→«M2/M3/M4».
    # Только в токенах, где есть цифра/латиница (не трогаем русские слова-цвета).
    _CYR2LAT = {'А':'A','В':'B','Е':'E','К':'K','М':'M','Н':'H','О':'O',
                'Р':'P','С':'C','Т':'T','Х':'X','У':'Y','а':'a','е':'e','о':'o','р':'p','с':'c','х':'x'}
    def _fix_homoglyph_tok(tok):
        if re.search(r'[0-9A-Za-z]', tok) and re.search(r'[АВЕКМНОРСТХУаеорсх]', tok):
            return ''.join(_CYR2LAT.get(ch, ch) for ch in tok)
        return tok
    n = ' '.join(_fix_homoglyph_tok(t) for t in n.split())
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
    # ─ Убираем знак рубля и пустые ценники
    n = re.sub(r'[-–]\s*₽\s*$', '', n).strip()
    n = re.sub(r'₽', '', n).strip()
    # ─ Убираем маркеры-буллеты и слово "прайс" в начале строки
    n = re.sub(r'(?i)^\s*(?:прайс\s*)?[\s•·\-–—*]*', '', n).strip()
    n = re.sub(r'^\s*\d+[\.\)]\s*', '', n).strip()  # Убираем ведущие "1.", "2)", "3."

    # ─ Вставляем пробел между цифрой и Про/Мини (16Pro -> 16 Pro, 3Про -> 3 Про)
    # Используем (?!\w) вместо \b для корректной работы с кириллицей
    n = re.sub(r'(?i)(\d)(Pro|Про|Max|Макс|Plus|Плюс|Mini|Мини)(?!\w|а-яА-Я)', r'\1 \2', n)

    # ─ Mac/iPad: iMac M4 (/1TB) → iMac M4 1TB ─
    n = re.sub(r'\[\s*[xX\-\s]*\s*\]\s*', '', n)               # убираем [ ] или [x] где угодно
    n = re.sub(r'(?i)[-–—]*\s*\[\s*[xX\-\s]*\s*\]\s*$', '', n).strip() # убираем - [] на конце
    n = re.sub(r'\(\s*/?(\d+(?:GB|TB|gb|tb))\s*\)', r'\1', n, flags=re.IGNORECASE)  # (/1TB) → 1TB
    
    # ─ Убираем количество "- 1 шт", "130шт", "х2", "x 5"
    n = re.sub(r'(?i)[-–—]*\s*\d+\s*шт\.?', '', n)
    n = re.sub(r'(?i)\b\d+\s*шт\b', '', n)
    n = re.sub(r'(?i)(?:^|\s)[-–—]*\s*(х|x)\s*\d+\b', ' ', n)
    # iPad: WIFI → Wi-Fi; заглавная IPad → iPad
    n = re.sub(r'(?i)\bIPad\b', 'iPad', n)
    n = re.sub(r'(?i)\bWIFI\b', 'Wi-Fi', n)
    # Magic Keyboard/Case * Wi-Fi / - Wi-Fi → убираем везде
    n = re.sub(r'(?i)\s*[-*]\s*Wi-Fi\b', '', n)
    # iPad год в скобки: "iPad 11 512GB Blue Wi-Fi 2025" → "iPad 11 (2025) 512GB Blue Wi-Fi"
    def _ipad_year(m):
        pre, mem, color, year = m.group(1), m.group(2), m.group(3), m.group(4)
        return f"{pre} ({year}) {mem} {color} Wi-Fi".strip()
    n = re.sub(
        r'(?i)(iPad(?:\s+(?:Pro|Air|Mini))?\s+\d+(?:\s+M\d+)?)\s+(\d+GB)\s+([A-Za-z]+)\s+Wi-Fi\s+(20\d{2})\b',
        _ipad_year, n
    )
    # iPad год без Wi-Fi: "iPad 11 512GB Blue 2025" → "iPad 11 (2025) 512GB Blue"
    def _ipad_year2(m):
        pre, mem, color, year = m.group(1), m.group(2), m.group(3), m.group(4)
        return f"{pre} ({year}) {mem} {color}".strip()
    n = re.sub(
        r'(?i)(iPad(?:\s+(?:Pro|Air|Mini))?\s+\d+(?:\s+M\d+)?)\s+(\d+GB)\s+([A-Za-z]+)\s+(20\d{2})\b',
        _ipad_year2, n
    )

    # ─ Samsung: убираем ложное Watch у телефонов, SM- в скобках ─
    # S25 Watch Ultra / S24 Watch Ultra → S25 Ultra / S24 Ultra
    n = re.sub(r'(?i)\b(S\d{2}(?:\s+FE)?(?:\s+5G)?)\s+Watch\s+(Ultra|Plus|Edge)', r'Samsung Galaxy \1 \2', n)

    # ─ SanDisk: Watch прилип к флешке + дубликация объёма ─
    if 'sandisk' in n.lower():
        n = re.sub(r'(?i)\bWatch\s+', '', n)
        n = re.sub(r'(?i)(\d+GB)\s*(.*?)\s*-\s*\d+GB', r'\1 \2', n)

    # ─ Яндекс: восстановить "Станция" если его пропустили ─
    if 'яндекс' in n.lower() and 'станция' not in n.lower():
        yandex_models = r'(Дуо|Макс|Стрит|Миди|Лайт|Мини)'
        n = re.sub(r'(?i)(Яндекс)\s+' + yandex_models, r'\1 Станция \2', n)

    # ── AirPods / EarPods нормализация ────────────────────────────
    lower_n_check = n.lower()
    if 'airpods' in lower_n_check or 'earpods' in lower_n_check:
        # "Apple AirPods 4" → "AirPods 4" (Apple в бренде, не нужен)
        n = re.sub(r'(?i)\bApple\s+(AirPods|EarPods)\b', r'\1', n)
        # "с шумоподавлением" / "с шумуоподавлением" → "ANC"
        n = re.sub(r'(?i)\(?\s*с\s+шуму?оподавлением\s*\)?', ' ANC', n)
        # "AirPods 4 (2024) ANC" → "AirPods 4 ANC (2024)"  (год в конец)
        n = re.sub(r'(?i)(AirPods\s+(?:Pro\s*\d?|Max|\d))\s+\((\d{4})\)\s+(ANC)',
                   r'\1 \3 (\2)', n)
        # "кейс" — лишнее слово
        n = re.sub(r'(?i)\s+кейс\b', '', n)
        # "EarPods с разъёмом Lighting/Lightning/USB-C" → "EarPods Lightning" / "EarPods USB-C"
        def _fix_connector(m):
            c = m.group(1).strip()
            if re.match(r'(?i)lighti?ng', c): return ' Lightning'
            if re.match(r'(?i)usb.?c', c): return ' USB-C'
            return ' ' + c
        n = re.sub(r'(?i)\s*с\s+разъёмом\s+(lightning|lighting|usb-?c)', _fix_connector, n)
        n = re.sub(r'(?i)\bLighting\b', 'Lightning', n)  # опечатка везде
        # "AirPods Pro 2 USB-C (2023) MagSafe" → "AirPods Pro 2 MagSafe USB-C (2023)"
        n = re.sub(
            r'(?i)(AirPods\s+Pro\s*\d?)\s+(USB-C)\s+\((\d{4})\)\s+(MagSafe)',
            r'\1 \4 \2 (\3)', n
        )
        # Регистр: AirPods pro → AirPods Pro, AirPods MAX → AirPods Max
        n = re.sub(r'\bAirPods\s+pro\b', 'AirPods Pro', n)
        n = re.sub(r'\bAirPods\s+MAX\b', 'AirPods Max', n)

    # Яндекс Станции (очистка лишних слов и перевод цветов на русский)
    if 'яндекс' in n.lower():
        n = re.sub(r'(?i)Яндекс Станция Станция', 'Яндекс Станция', n)
        n = re.sub(r'(?i),\s*\d+Вт', '', n)
        n = re.sub(r'(?i)\s*с голосовым помощником Алиса( на YaGPT)?( Zigbee)?', '', n)
        n = re.sub(r'(?i)\s*Zigbee', '', n)
        n = re.sub(r'(?i)\bBlack\b', 'Чёрный', n)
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
    
    # Унификация кириллической Ё (теперь основня — с Ё)
    n = n.replace('Черный', 'Чёрный').replace('черный', 'чёрный')
    n = n.replace('Желтый', 'Жёлтый').replace('желтый', 'жёлтый')
    
    n = re.sub(r'(?i)горчичный', 'Mustard', n)
    
    lower_n = n.lower()
    
    # Samsung: Восстанавливаем Galaxy Watch для моделей Classic/Pro, которые пишутся как просто "Watch 6 Classic"
    if re.search(r'(?i)\bwatch\s*(8\s*classic|7\s*classic|6\s*classic|5\s*pro|4\s*classic)\b', n):
        n = re.sub(r'(?i)\bwatch\s*(8\s*classic|7\s*classic|6\s*classic|5\s*pro|4\s*classic)\b', r'Galaxy Watch \1', n)
    # Исправляем опечатку продавцов "Galaxy Series 6 Classic" -> "Galaxy Watch 6 Classic"
    n = re.sub(r'(?i)\bGalaxy\s+Series\s+(?=\d|Classic|Pro)', 'Galaxy Watch ', n)
        
    # Apple: Добавляем "Apple" к голым Pencil
    if not any(x in lower_n for x in ['apple', 'samsung', 'galaxy', 'xiaomi', 'pixel', 'garmin', 'bose', 'sony', 'huawei', 'honor']):
        n = re.sub(r'(?i)\b(Pencil\s*(?:Pro|USB-C|[12])?)\b', r'Apple \1', n)

    # Apple Watch: Добавляем "Watch" к "голым" названиям часов (без Apple — он в столбце Бренд)
    # Watch ремешлы: сталь → Stainless Steel, link bracelet → Link Bracelet
    if 'watch' in lower_n:
        n = re.sub(r'(?i)\bсталь\b', 'Stainless Steel', n)
        n = re.sub(r'(?i)\blink\s+bracelet\b', 'Link Bracelet', n)
        # "Ultra 3 49 Black Titanium with Anchor Blue Ocean band" → "... (Anchor Blue Ocean Band)"
        n = re.sub(r'(?i)\s+with\s+(.+?)\s+band\b', r' (\1 Band)', n)
        # размер без mm → добавить mm
        n = re.sub(r'(?i)(watch\b.{0,60}?)\s+(40|41|42|44|45|46|49)(?!\s*mm)', r'\1 \2mm', n)
    _watch_ignore = ['samsung', 'galaxy', 'xiaomi', 'pixel', 'garmin', 'bose', 'sony', 'huawei', 'honor', 'sandisk', 
                     's20', 's21', 's22', 's23', 's24', 's25', 's26', 's27', 'mi ', 'poco', 'redmi', 'vivo', 'oppo', 'realme', 'oneplus', 'infinix', 'zte', 'nubia']
    if not any(x in lower_n for x in _watch_ignore):
        # AW S11 -> Watch SE / Series ...
        n = re.sub(r'(?i)\bAW\s+(?=S?1?[0-9]\b)', 'Watch ', n)
        # S11 46, S10 42, s9 45 — только если нет уже "Watch"
        if 'watch' not in n.lower():
            n = re.sub(r'(?i)\b[Ss]?([789]|1[01])\s+(40|41|42|44|45|46|49)(?:mm|мм)?\b', r'Watch Series \1 \2mm', n)
        # SE 40, SE 44
        if 'watch' not in n.lower():
            n = re.sub(r'(?i)\bSE\s*(40|44)(?:mm|мм)?\b', r'Watch SE \1mm', n)
        # SE 2024
        if 'watch' not in n.lower():
            n = re.sub(r'(?i)\bSE\s*(20[2-9][0-9])\b', r'Watch SE \1', n)
        # Ultra 2 49, Ultra 3
        if 'watch' not in n.lower():
            n = re.sub(r'(?i)\b(Ultra\s*[23]?)\s*(49mm|49)?\b', r'Watch \1 \2', n)

    # Apple iPad: Обязательное указание Wi-Fi или Cellular (но пропускаем аксессуары)
    if 'ipad' in lower_n and not any(acc in lower_n for acc in ['keyboard', 'folio', 'pencil', 'smart', 'magic']):
        if not any(x in lower_n for x in ['wi-fi', 'wifi', 'cellular', 'lte', '5g', '4g']):
            mem_match = re.search(r'\b(\d{2,4}\s*(?:gb|гб|tb|тб))\b', n, re.IGNORECASE)
            if mem_match:
                n = n[:mem_match.start()] + 'Wi-Fi ' + n[mem_match.start():]
            else:
                n = n + ' Wi-Fi'

    # Garmin: Добавляем Garmin к названиям линеек, если его там нет
    lower_n = n.lower()
    if 'garmin' not in lower_n:
        n = re.sub(r'(?i)\b(tactix|fenix|venu|forerunner|hrm|instinct|lily|marq|index sleep)\b', r'Garmin \1', n)

    # Очистка дублей Watch
    # "Apple Watch Series Apple Watch Series 10" -> "Watch Series 10"
    n = re.sub(r'(?i)(?:Apple\s+)?Watch\s+(?:Apple\s+)?Watch\s+', 'Watch ', n)
    n = re.sub(r'(?i)(Apple\s+Watch\s+)+', 'Watch ', n)
    n = re.sub(r'(?i)\bApple\s+Watch\b', 'Watch', n)
    n = re.sub(r'(?i)Watch\s+SS\b', 'Watch S', n)

    n = _strip_article(n)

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
    if '1' in sim_lower and 'sim' in sim_lower:
        return 'SIM'
    if 'sim' in sim_lower:
        return 'SIM'
    return ""


def _apply_context(name: str, ctx_prefix: str) -> str:
    """Добавляем недостающие слова контекст-префикса к названию, избегая дублирования."""
    if not ctx_prefix or not name:
        return name
    
    ctx_words = [w for w in ctx_prefix.split() if len(w) >= 2]
    if not ctx_words:
        return name
        
    main_keyword = ctx_words[0].lower()
    
    # Если главное слово вообще не в названии
    if main_keyword not in name.lower():
        prefix_words = []
        lower_name = name.lower()
        # Добавляем только те слова из префикса, которых ещё нет в названии
        for w in ctx_prefix.split():
            # Если слово короткое, или его нет в названии
            if len(w) < 2 or w.lower() not in lower_name:
                prefix_words.append(w)
                
        if prefix_words:
            return f"{' '.join(prefix_words)} {name}"
            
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
        if _TRANSIT_RE.search(line): continue  # «в пути» — не в наличии
        if _INFO_RE.search(line): continue
        if _REJECT_RE.search(line): continue  # дефекты/скол/лок/ASIS

        # Мусорные строки-заголовки
        if len(line) > 100: continue
        if '|' in line: continue
        if re.search(r'(?i)(прайс|отзыв\w*|магазин\w*|работа\w*|опт)', line): continue
        if re.search(r'(?i)(прайс|отзыв\w*|магазин\w*|работа\w*|опт)', line): continue

        # Извлечение цены
        parsed = _extract_price(line)

        if parsed is None:
            # Заголовок (без цены)
            cleaned = _clean_name(line)
            # НЕ-товарный заголовок (обмен валют/крипта/работа/доставка) СБРАСЫВАЕТ
            # липкий контекст: иначе строки под ним наследуют бренд предыдущего
            # блока (так LEGO из прайса «Stock» уезжало в чужую категорию)
            if re.search(r'(?i)usdt|юсдт|крипт|обмен\s+валют|\bbtc\b|курс\s|'
                         r'доставк|вакансия|работ[аы]\b', line):
                ctx_brand = ctx_category = ctx_prefix = ""
                continue
            if cleaned and len(cleaned) > 1:
                brand, cat = _detect_brand(cleaned.lower())
                if brand:
                    ctx_brand = brand
                if cat:
                    ctx_category = cat
                # Обновляем prefix только если нашли ключевое слово продукта
                if _has_product_keyword(cleaned.lower()):
                    if '/' in cleaned or ',' in cleaned:
                        found_pname = ""
                        for b_data in BRANDS.values():
                            for p_name, p_data in b_data["products"].items():
                                for a in p_data["aliases"]:
                                    if len(a) >= 3 and re.search(r'\b' + re.escape(a.lower()) + r'\b', cleaned.lower()):
                                        found_pname = p_name
                                        break
                                if found_pname: break
                            if found_pname: break
                        ctx_prefix = found_pname or cleaned.split('/')[0]
                    else:
                        ctx_prefix = cleaned
            continue

        name_raw, price, tail = parsed

        # Чистим название, добавляя важный хвост после цены (если там было написано USB-C или LTE)
        name_clean = _clean_name(f"{name_raw} {tail}".strip())
        if not name_clean or len(name_clean) < 2:
            continue

        # Сохраняем бренд до нормализации, чтобы не потерять короткие названия (напр., "JBL Go 3" -> "Go 3")
        raw_brand, raw_cat = _detect_brand(name_clean.lower())

        # Вырезаем Артикул (SKU) из названия ДО нормализации,
        # чтобы важные ревизии (например CFI-1216A) не затерялись
        extracted_sku = ""
        extracted_revision = ""

        # 1. Ловим CFI-артикулы в квадратных скобках [CFI7119] или [CFI-1216A]
        # А также без скобок: CFI-1216A
        cfi_match = re.search(r'\[?\s*(CFI-?\d{4,5}[A-Z]?)\s*[^\]]*\]?', name_clean, re.IGNORECASE)
        if cfi_match:
            extracted_sku = cfi_match.group(1).upper()
            # Убираем весь блок в квадратных скобках из названия
            name_clean = re.sub(r'\[[^\]]*CFI[^\]]*\]', '', name_clean, flags=re.IGNORECASE)
            name_clean = re.sub(r'\b' + re.escape(cfi_match.group(1)) + r'\b', '', name_clean, flags=re.IGNORECASE)

        # 2. Ловим текстовые ревизии: "2 ревизия", "Вторая ревизия", "1 ревизия" и т.д.
        rev_text_match = re.search(
            r'[\(\-]?\s*((?:вторая|первая|третья|2|1|3)\s+ревизия)\s*[\)]?',
            name_clean, re.IGNORECASE
        )
        if rev_text_match:
            extracted_revision = rev_text_match.group(1).strip()
            name_clean = name_clean[:rev_text_match.start()] + name_clean[rev_text_match.end():]

        # 3. Samsung Model Numbers (SM-[A-Z0-9]+)
        if not extracted_sku:
            sm_match = re.search(r'\b(SM-[A-Z0-9]{3,8})\b', name_clean, re.IGNORECASE)
            if sm_match:
                extracted_sku = sm_match.group(1).upper()
                name_clean = re.sub(r'[\(\s]*' + re.escape(sm_match.group(1)) + r'[\)\s]*', ' ', name_clean, flags=re.IGNORECASE)

        # 4. Apple Model Numbers (строго UPPERCASE, длина 4+)
        if not extracted_sku:
            sku_match = re.search(r'\b([MAZCSF][A-Z0-9]{4,9}(?:/[A-Z]+)?)\b', name_clean)
            if sku_match:
                pot_sku = sku_match.group(1).upper()
                if not re.match(r'^(?:SONY|XBOX|PRO|SLIM|MAX|PLUS|ULTRA|STORM|SQUAD|SPACE|STEEL)$', pot_sku, re.IGNORECASE):
                    extracted_sku = pot_sku
                    name_clean = re.sub(r'[\(\s]*' + re.escape(sku_match.group(1)) + r'[\)\s]*', ' ', name_clean, flags=re.IGNORECASE)

        # Очистка мусорных/коротких/разорванных префиксов SM-, которые не поймались как SKU (напр. "(SM- ")
        name_clean = re.sub(r'(?i)\s*\(\s*SM-[A-Z0-9]*\)?\s*', ' ', name_clean)
        name_clean = re.sub(r'(?i)\s*\bSM-[A-Z0-9]*\b\s*', ' ', name_clean)

        # Форматируем CFI-код с дефисом: CFI7119 → CFI-7119, CFI2116A → CFI-2116A
        def _fmt_cfi(raw: str) -> str:
            raw = raw.upper().replace('-', '')
            # CFI + цифры + возможная буква
            m = re.match(r'^CFI(\d{4,5}[A-Z]?)$', raw)
            if m:
                return f"CFI-{m.group(1)}"
            return raw

        # Если есть CFI — вшиваем в название: "..., CFI-2116"
        if extracted_sku and extracted_sku.upper().startswith('CFI'):
            cfi_fmt = _fmt_cfi(extracted_sku)
            name_clean = f"{name_clean.strip()}, {cfi_fmt}"
            extracted_sku = cfi_fmt  # сохраняем форматированный

        # Если есть ревизия в тексте — добавляем в скобках в конец
        if extracted_revision and extracted_revision.lower() not in name_clean.lower():
            name_clean = f"{name_clean.strip()} ({extracted_revision})"

        name_clean = re.sub(r'\s*\(\s*\)\s*', ' ', name_clean)
        name_clean = re.sub(r'\s+', ' ', name_clean).strip()

        # Нормализуем короткие обрывки до применения контекста (20w → Power Adapter)
        name_clean = _normalize_via_dict(name_clean)

        # Аксессуар (зарядка/адаптер/кабель/Deppa/MagSafe/переходник или чистая
        # мощность NNW без устройства) — НЕ наследует контекст раздела iPhone,
        # всегда категория «Аксессуары». Иначе зарядки в разделе iPhone
        # ошибочно становятся телефонами.
        _nl = name_clean.lower()
        _is_acc = bool(re.search(
            r'\b(deppa|magsafe|power\s*adapter|адаптер|зарядк\w*|charger|'
            r'кабель|cable|переходник|док[\s-]?станц)\b', _nl))
        if not _is_acc and re.search(r'\b\d{1,3}\s*w\b', _nl):
            if (not re.search(r'\b\d+\s*(gb|гб|tb|тб)\b', _nl)
                    and not re.search(r'\b(iphone|ipad|macbook|imac|mac\s*mini|'
                                      r'watch|airpods|galaxy|pixel|dyson|garmin)\b', _nl)):
                _is_acc = True

        # Применяем контекст: если нет ключевого продукта И это не аксессуар
        if not _is_acc and not _has_product_keyword(_nl):
            name_clean = _apply_context(name_clean, ctx_prefix)

        # Вычисляем финальный бренд и категорию
        brand, cat = _detect_brand(name_clean.lower())
        if not brand:
            brand = raw_brand or ctx_brand
        if _is_acc:
            cat = "Аксессуары"
        elif not cat:
            cat = raw_cat or ctx_category
        if not brand:
            continue
            
        # Huawei Watch fix: if brand is Huawei and "watch" in name, it's a smartwatch
        if brand == "Huawei" and "watch" in name_clean.lower():
            cat = "Часы"
            
        # ─── ОТБРАКОВКА НЕПОЛНЫХ ПОЗИЦИЙ (СЛИШКОМ МАЛО ИНФОРМАЦИИ) ───
        lower_nom = name_clean.lower()
        
        # 1. Адаптеры питания без мощности (нет цифр + w/вт)
        if re.search(r'\b(power adapter|адаптер|блок питания|зарядка)\b', lower_nom):
            if not re.search(r'\d+\s*(w|вт)\b', lower_nom):
                continue  # Выкидываем: не указана мощность (например 20W)
                
        # 2. Магнитная зарядка Watch без длины кабеля (1m / 2m) или других параметров
        if 'magnetic charger' in lower_nom or 'магнитная зарядка' in lower_nom:
            if not re.search(r'\d+\s*(m|м)\b', lower_nom):
                continue  # Выкидываем: нет длины
                
        # 3. Partybox без указания количества микрофонов (если это портативные)
        # Partybox Encore Essential и On the go продаются с микрофонами, если микрофон не указан - это неполная инфа
        if 'partybox encore essential' in lower_nom or 'partybox on the go' in lower_nom:
            if not re.search(r'\b(mic|микр|микрофон)\b', lower_nom):
                continue
                
        # 4. Обрезанные или неясные позиции
        if 'доп батарея' in lower_nom and not re.search(r'\d+\s*(mah|мач)', lower_nom) and 'partybox' not in lower_nom:
            # Если это просто "Доп батарея Partybo" (обрезано), тоже выкидываем
            continue
        if lower_nom.endswith('partybo'):
            continue
        # Ищем eSIM/SIM и в очищенном хвосте, и в самом названии!
        sim_info = ""
        sim_match = re.search(r'(e[\s-]?sim|esim|е\s*sim|\d*\s*sim\s*\+\s*e?\s*sim|2\s*sim|dual\s*sim|2sim|1\s*sim)',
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
        name_clean = re.sub(r'(?i)(?:e[\s-]?sim|esim|е\s*sim|\d*\s*sim\s*\+\s*e?\s*sim|2\s*sim|dual\s*sim|1\s*sim|\(\s*1\s*sim\s*\+\s*e\s*sim\s*\)|\(\s*esim\s*\)|\(\s*2\s*sim\s*\)|\(\s*1\s*sim\s*\)|\(\s*sim\s*\)|\(\s*физсим\s*\)|\(\s*1sim\s*\))', '', name_clean).strip()
        
        if formatted_sim and formatted_sim.lower() not in name_clean.lower():
            name_clean = f"{name_clean} {formatted_sim}".strip()
            name_clean = re.sub(r'\s+', ' ', name_clean)



        # Пропускаем позиции, если это "голая" консоль без указания ревизии, памяти, версии (Slim/Pro) или SKU
        lower_nom = name_clean.lower()
        bare_consoles = {
            'playstation', 'playstation 4', 'playstation 5', 'ps 4', 'ps 5', 'ps4', 'ps5',
            'xbox', 'nintendo switch', 'meta quest', 'steam deck'
        }
        if lower_nom in bare_consoles and not extracted_sku:
            continue

        # СТРОГАЯ ПРОВЕРКА (отсев неполноценных позиций)
        stor = _detect_storage(lower_nom)
        col = _detect_color(lower_nom)
        
        if cat in ["Смартфоны", "Планшеты"]:
            if not stor:
                continue
            if not col and brand == "Apple": 
                # Обязательно цвет для Apple (iPhone/iPad)
                continue
            if cat == "Смартфоны" and brand == "Apple" and not formatted_sim:
                # Обязательно тип SIM-карты для iPhone
                continue
                
        if cat == "Компьютеры и ноутбуки" and brand == "Apple":
            if not stor:
                continue

        # Пропускаем "AirPods Blue", "AirPods Dark Forest" и т.п. — только цвет, нет модели/номера
        _bare_colors = (r'blue|midnight|starlight|white|black|red|pink|purple|yellow|green|orange|beige|'
                        r'dark\s+forest|frost\s+blue|tan|silver|gold|sky|coral|teal|navy|'
                        r'синий|белый|черный|красный|розовый|фиолетовый|зеленый|оранжевый|бежевый|серый')
        if re.match(rf'(?i)^airpods\s+({_bare_colors})$', name_clean.strip()):
            continue

        # ─── ВАЛИДАТОР НЕСОВМЕСТИМОСТИ КАТЕГОРИИ ───
        # Контекст-заголовок «AirPods» ошибочно приклеивается к строкам
        # iPhone («AirPods 17 pro max 256GB» = iPhone 17 Pro Max). AirPods
        # физически не бывают с памятью GB/TB, eSIM и «pro max».
        fix = _fix_category_mismatch(brand, cat, name_clean, price, formatted_sim)
        if fix is None:
            continue  # неисправимое противоречие — отбрасываем мусор
        brand, cat, name_clean = fix

        items.append({
            "brand": brand,
            "product": name_clean,
            "model": "",
            "storage": _detect_storage(name_clean.lower()),
            "color": _detect_color(name_clean.lower()),
            "connectivity": "",
            "flags": extracted_flag,
            "price": price,
            "sku_display": extracted_sku,
            "category": cat or "Остальное",
        })

    return items


def parse_message(text: str) -> dict:
    items = parse_pricelist(text)
    return items[0] if items else {}
