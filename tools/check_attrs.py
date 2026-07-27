#!/usr/bin/env python3
"""Контроль ПОТЕРИ АТРИБУТОВ при канонизации.

Отвечает на вопрос «почему чиним одно — ломается другое»: берёт сырые имена
из базы, вытаскивает из них ключевые факты (память, цвет, SIM, связь, размер
оправы, мощность) и проверяет, что каждый факт дожил до итогового имени,
которое видит клиент. Любая правка регэкспов, которая молча съедает атрибут
(как было с «SIM + eSIM» → «eSIM»), всплывает здесь сразу.

Запуск на сервере:
    cd /root/sellbuybot && venv/bin/python3 tools/check_attrs.py
Выход: 0 — потерь нет, 1 — есть (список примеров).
"""
import asyncio
import re
import sys
from collections import Counter

sys.path.insert(0, '/root/sellbuybot')

# факт → (как найти в сыром имени, как найти в каноне)
CHECKS = [
    ("память", r'\b\d{3,4}\s*(?:gb|гб)\b|\b[124]\s*(?:tb|тб)\b',
     r'\b\d{3,4}GB\b|\b[124]TB\b'),
    ("SIM физическая", r'(?<!e)\bsim\b(?!\s*[-–]\s*free)|\bдве\s+сим|\b2\s*sim\b',
     r'\bSIM\b'),
    ("eSIM", r'\be-?sim\b', r'\beSIM\b'),
    ("связь", r'\bcellular\b|\blte\b|\bwi-?fi\b', r'\bCellular\b|\bLTE\b|\bWi-?Fi\b'),
    ("размер оправы", r'\b(?:4[4-9]|5[0-6])\s*(?:mm|мм)\b', r'\b(?:4[4-9]|5[0-6])\s*(?:мм|mm)\b'),
    ("мощность", r'\b\d{2,3}\s*w\b', r'\b\d{2,3}\s*[WВ]'),
]


async def main():
    from database import get_parser_items
    from parser_module import (_canonicalize_name, _clean_display,
                                _quality_verdict, _reclassify)

    items = await get_parser_items()
    lost = Counter()
    examples = {}

    for it in items:
        raw = (it.get('full_name') or '')
        brand = it.get('brand') or ''
        if not raw:
            continue
        canon, noise = _canonicalize_name(raw, brand)
        if noise or not canon:
            continue                       # ушло в карантин — это не потеря
        shown = _clean_display(canon)
        cat = _reclassify(it.get('category') or '', canon)
        if _quality_verdict(brand, cat, shown, it.get('our_price') or 50000)[0] != 'clean':
            continue                       # отсеяно фильтром качества — тоже не потеря
        low_raw, low_shown = raw.lower(), shown.lower()
        for name, pat_raw, pat_canon in CHECKS:
            if re.search(pat_raw, low_raw, re.I) and not re.search(pat_canon, shown, re.I):
                lost[name] += 1
                examples.setdefault(name, []).append((raw[:60], shown[:60]))

    print(f"проверено позиций: {len(items)}")
    if not lost:
        print("✅ потерь ключевых атрибутов нет")
        return 0
    print("\n❌ ПОТЕРЯННЫЕ АТРИБУТЫ:")
    for name, cnt in lost.most_common():
        print(f"\n  {name}: {cnt}")
        for raw, shown in examples[name][:3]:
            print(f"      было:  {raw!r}")
            print(f"      стало: {shown!r}")
    return 1


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
