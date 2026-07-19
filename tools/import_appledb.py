#!/usr/bin/env python3
"""Импорт эталонной базы устройств Apple/Beats из AppleDB (appledb.dev).

Скачивает https://api.appledb.dev/device/main.json (~1900 устройств) и
генерирует компактный appledb_ref.json в корне репо:
  {"devices": [{"name","type","released","colors":[..],"models":[A-коды]}]}

Парсер использует его для валидации позиций (нет в базе → карантин)
и как источник ФИНИТНЫХ официальных цветов по каждой модели.

Запуск:  python3 tools/import_appledb.py [путь_к_скачанному_main.json]
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://api.appledb.dev/device/main.json"
OUT = Path(__file__).resolve().parent.parent / "appledb_ref.json"

# Типы, которые нам нужны (весь ассортимент магазина)
TYPES = {
    "iPhone", "iPad", "iPad Air", "iPad Pro", "iPad mini",
    "MacBook Air", "MacBook Pro", "iMac", "Mac mini", "Mac Studio", "Mac Pro",
    "AirPods", "Beats Headphones", "Beats Earbuds", "Beats Speakers",
    "Apple Watch", "HomePod", "Apple TV", "AirTag", "Apple Pencil",
}
MIN_RELEASED = "2015"   # старьё не тащим

# Синонимы: AppleDB именует по чипу, поставщики — по поколению
EXTRA_ALIASES = {
    "iPad (A16)": "iPad 11",
    "iPad mini (A17 Pro)": "iPad mini 7",
    "MacBook Air (M1, 2020)": "MacBook Air 13 M1",   # M1 Air был только 13"
}


def _rel(x):
    r = x.get("released") or ""
    if isinstance(r, list):
        r = r[0] if r else ""
    return r


def _norm_name(name: str) -> str:
    """'MacBook Pro (14-inch, M5 Max, 2025)' → 'macbook pro 14 m5 max'"""
    s = name.lower()
    s = re.sub(r"\(left[^)]*\)|\(right[^)]*\)", " ", s)      # (Left)/(Right) у наушников
    s = re.sub(r"charging case", " ", s)
    s = re.sub(r"[(),]", " ", s)
    s = re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", s)          # 10th → 10
    s = re.sub(r"-inch\b|\binch\b", " ", s)
    s = re.sub(r"\bwi-?fi\b|\bcellular\b|\bgps\b|\+", " ", s)
    s = re.sub(r"\b20\d\d\b|\bnov\b|\bjan\b|\bjun\b", " ", s)  # даты
    s = re.sub(r"\b\d+-core\b", " ", s)                       # 14-core
    s = re.sub(r"generation\b", " ", s)
    s = re.sub(r"\bgen\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def main():
    if len(sys.argv) > 1:
        raw = json.load(open(sys.argv[1]))
    else:
        print("Скачиваю", URL)
        with urllib.request.urlopen(URL, timeout=120) as r:
            raw = json.load(r)

    seen = {}
    for x in raw:
        if x.get("type") not in TYPES:
            continue
        rel = _rel(x)
        if rel and rel < MIN_RELEASED:
            continue
        name = x.get("name") or ""
        # спец-издания (JENNIE/Minecraft/…) сворачиваем к базовой модели
        base_name = re.sub(r"\s*[-–]\s*\w+$", "", name) if " Edition" in name else name
        norm = _norm_name(base_name)
        if not norm:
            continue
        e = seen.setdefault(norm, {
            "name": base_name.split(" Edition")[0].strip(),
            "type": x.get("type"), "released": rel,
            "colors": set(), "models": set(),
        })
        for c in (x.get("colors") or []):
            e["colors"].add(c.get("name", ""))
        for m in (x.get("model") or []):
            e["models"].add(m)
        if rel and (not e["released"] or rel < e["released"]):
            e["released"] = rel

    # синонимы поколений
    for db_name, alias in EXTRA_ALIASES.items():
        norm_src = _norm_name(db_name)
        if norm_src in seen:
            seen[_norm_name(alias)] = dict(seen[norm_src])

    devices = []
    for norm, e in sorted(seen.items()):
        devices.append({
            "norm": norm, "name": e["name"], "type": e["type"],
            "released": e["released"],
            "colors": sorted(c for c in e["colors"] if c),
            "models": sorted(e["models"]),
        })
    OUT.write_text(json.dumps({"source": URL, "devices": devices},
                              ensure_ascii=False, indent=1))
    import collections
    t = collections.Counter(d["type"] for d in devices)
    print(f"OK: {len(devices)} моделей → {OUT}")
    print(dict(sorted(t.items(), key=lambda i: -i[1])))


if __name__ == "__main__":
    main()
