#!/usr/bin/env python3
"""Импорт эталонной базы наборов LEGO из Rebrickable (открытый каталог).

Скачивает https://cdn.rebrickable.com/media/downloads/sets.csv.gz (~27k наборов
за всю историю) и генерирует lego_ref.json: {номер_набора: {name, year}}.
Берём наборы с 2015 года с номерными артикулами (4-7 цифр) — то, что реально
встречается у поставщиков. Парсер валидирует LEGO-позиции по номеру набора.

Запуск:  python3 tools/import_lego.py [путь_к_sets.csv]
"""
import csv
import gzip
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://cdn.rebrickable.com/media/downloads/sets.csv.gz"
OUT = Path(__file__).resolve().parent.parent / "lego_ref.json"
MIN_YEAR = 2015


def main():
    if len(sys.argv) > 1:
        rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
    else:
        print("Скачиваю", URL)
        with urllib.request.urlopen(URL, timeout=120) as r:
            data = gzip.decompress(r.read())
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8"))))

    sets = {}
    for row in rows:
        try:
            year = int(row.get("year") or 0)
        except ValueError:
            continue
        if year < MIN_YEAR:
            continue
        # set_num вида «42160-1» → артикул «42160»; только числовые артикулы
        m = re.fullmatch(r"(\d{4,7})-\d+", row.get("set_num") or "")
        if not m:
            continue
        num = m.group(1)
        # при дублях (переиздания -1/-2) держим самый свежий год
        if num not in sets or year > sets[num]["year"]:
            sets[num] = {"name": row.get("name") or "", "year": year}

    OUT.write_text(json.dumps({"source": URL, "min_year": MIN_YEAR, "sets": sets},
                              ensure_ascii=False))
    print(f"OK: {len(sets)} наборов LEGO (с {MIN_YEAR}) → {OUT}")


if __name__ == "__main__":
    main()
