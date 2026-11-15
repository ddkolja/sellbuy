"""
Парсер прайс-листов — разбирает текстовые и Excel прайсы в структурированные данные.

Поддерживает разные форматы:
  - Простой текст: "iPhone 16 Pro 128GB — 95000"
  - Табличный текст: разделители | или табуляция
  - Excel файлы (.xlsx)
"""

import re
import io
import logging
import math
from typing import Optional

from config import DEFAULT_MARKUP_PERCENT

logger = logging.getLogger(__name__)


def _parse_price(s: str) -> int:
    """Извлечь числовую цену из строки."""
    s = s.strip()
    # Убираем "руб", "₽", "р." и т.д.
    s = re.sub(r"[₽рР]\.?|руб\.?|rub\.?", "", s, flags=re.IGNORECASE).strip()
    # Убираем всё кроме цифр и точки
    cleaned = re.sub(r"[^\d.]", "", s)
    try:
        val = int(float(cleaned))
        if val <= 0 or val > 10_000_000:
            return 0
        return val
    except (ValueError, TypeError):
        return 0


def _apply_default_markup(cost: int) -> int:
    """Применить наценку по умолчанию."""
    if cost <= 0:
        return 0
    markup = cost * DEFAULT_MARKUP_PERCENT / 100
    # Округляем до 100 вверх
    price = cost + markup
    return int(math.ceil(price / 100) * 100)


def parse_text_pricelist(text: str) -> list[dict]:
    """
    Разобрать текстовый прайс-лист.

    Поддерживаемые форматы:
    1. "Товар — Цена" или "Товар - Цена"
    2. "Товар | Цена"
    3. "Товар\\tЦена" (табуляция)
    4. Многоколоночный: "Раздел | Бренд | Товар | Цена" или "Раздел | Бренд | Товар | Входная | Наша"

    Возвращает список {section, brand, product, cost, price}
    """
    lines = [l.strip() for l in text.strip().split("\n") if l.strip()]
    if not lines:
        return []

    products = []

    # Определяем формат по первой строке с данными
    # Проверяем есть ли разделитель |
    has_pipe = any("|" in line for line in lines[:5])
    has_tab = any("\t" in line for line in lines[:5])

    if has_pipe:
        products = _parse_pipe_format(lines)
    elif has_tab:
        products = _parse_tab_format(lines)
    else:
        products = _parse_simple_format(lines)

    return products


def _parse_pipe_format(lines: list[str]) -> list[dict]:
    """Разобрать формат с разделителем |"""
    products = []

    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        parts = [p for p in parts if p]

        if len(parts) < 2:
            continue

        # Пропускаем заголовки
        if any(h in parts[0].lower() for h in ["раздел", "бренд", "товар", "категория", "артикул"]):
            continue

        if len(parts) == 2:
            # Товар | Цена
            price = _parse_price(parts[1])
            if price > 0:
                products.append({
                    "section": "",
                    "brand": "",
                    "product": parts[0],
                    "cost": price,
                    "price": _apply_default_markup(price),
                })
        elif len(parts) == 3:
            # Бренд | Товар | Цена
            price = _parse_price(parts[2])
            if price > 0:
                products.append({
                    "section": "",
                    "brand": parts[0],
                    "product": parts[1],
                    "cost": price,
                    "price": _apply_default_markup(price),
                })
        elif len(parts) == 4:
            # Раздел | Бренд | Товар | Цена
            price = _parse_price(parts[3])
            if price > 0:
                products.append({
                    "section": parts[0],
                    "brand": parts[1],
                    "product": parts[2],
                    "cost": price,
                    "price": _apply_default_markup(price),
                })
        elif len(parts) >= 5:
            # Раздел | Бренд | Товар | Входная цена | Наша цена
            cost = _parse_price(parts[3])
            price = _parse_price(parts[4])
            if cost > 0:
                if price <= 0:
                    price = _apply_default_markup(cost)
                products.append({
                    "section": parts[0],
                    "brand": parts[1],
                    "product": parts[2],
                    "cost": cost,
                    "price": price,
                })

    return products


def _parse_tab_format(lines: list[str]) -> list[dict]:
    """Разобрать табличный формат (табуляция)."""
    products = []

    for line in lines:
        parts = [p.strip() for p in line.split("\t")]
        parts = [p for p in parts if p]

        if len(parts) < 2:
            continue

        # Пропускаем заголовки
        if any(h in parts[0].lower() for h in ["раздел", "бренд", "товар", "категория"]):
            continue

        if len(parts) == 2:
            price = _parse_price(parts[1])
            if price > 0:
                products.append({
                    "section": "", "brand": "", "product": parts[0],
                    "cost": price, "price": _apply_default_markup(price),
                })
        elif len(parts) == 3:
            price = _parse_price(parts[2])
            if price > 0:
                products.append({
                    "section": "", "brand": parts[0], "product": parts[1],
                    "cost": price, "price": _apply_default_markup(price),
                })
        elif len(parts) >= 4:
            cost = _parse_price(parts[-2]) if len(parts) >= 5 else _parse_price(parts[-1])
            price = _parse_price(parts[-1]) if len(parts) >= 5 else _apply_default_markup(cost)
            if cost > 0:
                products.append({
                    "section": parts[0] if len(parts) >= 4 else "",
                    "brand": parts[1] if len(parts) >= 4 else parts[0],
                    "product": parts[2] if len(parts) >= 4 else parts[1],
                    "cost": cost, "price": price if price > 0 else _apply_default_markup(cost),
                })

    return products


def _parse_simple_format(lines: list[str]) -> list[dict]:
    """Разобрать простой формат: 'Товар — Цена' или 'Товар 95000'."""
    products = []
    current_section = ""
    current_brand = ""

    for line in lines:
        # Строка-заголовок раздела (без цены, заканчивается на ":")
        if line.endswith(":") and not re.search(r"\d{4,}", line):
            current_section = line.rstrip(":").strip()
            continue

        # Строка-бренд (одно слово без цифр)
        if re.match(r"^[A-Za-zА-Яа-яЁё\s]+$", line) and len(line.split()) <= 3:
            current_brand = line.strip()
            continue

        # Пробуем найти цену
        # Формат: Товар — 95000 или Товар - 95 000 руб.
        match = re.match(r"^(.+?)\s*[—–\-]\s*(\d[\d\s.,]*)\s*(?:руб\.?|₽|р\.?)?\s*$", line)
        if match:
            product = match.group(1).strip()
            price = _parse_price(match.group(2))
            if price > 0:
                products.append({
                    "section": current_section, "brand": current_brand,
                    "product": product, "cost": price,
                    "price": _apply_default_markup(price),
                })
            continue

        # Формат: Товар 95000 (цена в конце строки)
        match = re.match(r"^(.+?)\s+(\d[\d\s]{2,})\s*(?:руб\.?|₽|р\.?)?\s*$", line)
        if match:
            product = match.group(1).strip()
            price = _parse_price(match.group(2))
            if price > 1000:  # Минимум 1000 чтобы не ловить артикулы
                products.append({
                    "section": current_section, "brand": current_brand,
                    "product": product, "cost": price,
                    "price": _apply_default_markup(price),
                })
            continue

    return products


def parse_excel_bytes(buf: bytes, filename: str = "") -> list[dict]:
    """
    Разобрать Excel файл (.xlsx).
    Возвращает список {section, brand, product, cost, price}
    """
    try:
        import openpyxl
    except ImportError:
        logger.error("openpyxl не установлен")
        return []

    try:
        wb = openpyxl.load_workbook(io.BytesIO(buf), read_only=True, data_only=True)
        ws = wb.active

        rows = []
        for row in ws.iter_rows():
            rows.append([str(cell.value or "").strip() for cell in row])

        if not rows:
            return []

        # Определяем маппинг колонок по заголовкам
        col_map = _detect_columns(rows[0])
        data_start = 1 if col_map else 0

        # Если заголовков нет — угадываем по количеству колонок
        if not col_map:
            ncols = len(rows[0])
            if ncols == 2:
                col_map = {"product": 0, "price": 1}
            elif ncols == 3:
                col_map = {"brand": 0, "product": 1, "price": 2}
            elif ncols == 4:
                col_map = {"section": 0, "brand": 1, "product": 2, "price": 3}
            elif ncols >= 5:
                col_map = {"section": 0, "brand": 1, "product": 2, "cost": 3, "price": 4}
            else:
                col_map = {"product": 0}

        products = []
        for row in rows[data_start:]:
            if not any(row):
                continue

            def get(field, _row=row):
                idx = col_map.get(field)
                return _row[idx] if idx is not None and idx < len(_row) else ""

            product = get("product")
            if not product or product == "None":
                continue

            cost = _parse_price(get("cost")) if "cost" in col_map else 0
            price = _parse_price(get("price")) if "price" in col_map else 0

            if cost <= 0 and price > 0:
                cost = price
            if price <= 0 and cost > 0:
                price = _apply_default_markup(cost)
            if cost <= 0 and price <= 0:
                continue

            products.append({
                "section": get("section"),
                "brand": get("brand"),
                "product": product,
                "cost": cost,
                "price": price,
            })

        return products

    except Exception as e:
        logger.error(f"Ошибка парсинга Excel: {e}")
        return []


def _detect_columns(header: list[str]) -> dict:
    """Определить маппинг колонок по заголовкам."""
    rules = {
        "section": ["раздел", "категория", "category", "тип", "section"],
        "brand": ["бренд", "brand", "марка", "производитель"],
        "product": ["товар", "наименование", "название", "name", "product", "модель"],
        "cost": ["входная", "закупка", "себест", "cost", "supplier", "вход"],
        "price": ["наша цена", "цена", "price", "розница", "продажа", "стоимость"],
    }

    mapping = {}
    for col_idx, col_name in enumerate(header):
        col_lower = str(col_name).lower().strip()
        for field, keywords in rules.items():
            if field not in mapping and any(kw in col_lower for kw in keywords):
                mapping[field] = col_idx
                break

    # Считаем маппинг валидным если нашли хотя бы "product"
    return mapping if "product" in mapping or "price" in mapping else {}
