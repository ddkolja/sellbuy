from datetime import datetime
from pathlib import Path
import shutil


ROOT = Path("/root/sellbuybot")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = Path(f"/root/sellbuybot-backups/devices-2026-{STAMP}")
BACKUP.mkdir(parents=True, exist_ok=True)


def patch_file(name: str, replacements: list[tuple[str, str]]) -> None:
    path = ROOT / name
    shutil.copy2(path, BACKUP / name)
    text = path.read_text(encoding="utf-8")
    for old, new in replacements:
        count = text.count(old)
        if count != 1:
            raise RuntimeError(f"{name}: expected one occurrence, got {count}: {old!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


patch_file(
    "dictionaries.py",
    [
        (
            '                "models": {\n                    "Pro 3": ["airpods pro 3", "air pods pro 3", "про 3"],',
            '                "models": {\n'
            '                    "5 Wireless": ["airpods 5 wireless", "air pods 5 wireless", "airpods 5 беспровод", "airpods 5 qi"],\n'
            '                    "5": ["airpods 5", "air pods 5", "аирподс 5", "эирподс 5"],\n'
            '                    "Pro 3": ["airpods pro 3", "air pods pro 3", "про 3"],',
        ),
        (
            '                "models": {\n                    "Ultra 3": ["watch ultra 3", "ultra 3", "ультра 3"],',
            '                "models": {\n'
            '                    "Ultra 4": ["watch ultra 4", "ultra 4", "ультра 4", "awu4"],\n'
            '                    "Ultra 3": ["watch ultra 3", "ultra 3", "ультра 3"],',
        ),
        (
            '                    "Series 11": ["series 11", "watch 11", "aw11", "s11 ", " s11 ", "series11", "apple watch 11", "s11\\t", "s11"],',
            '                    "Series 12": ["series 12", "watch 12", "aw12", "s12 ", " s12 ", "series12", "apple watch 12", "s12\\t", "s12"],\n'
            '                    "Series 11": ["series 11", "watch 11", "aw11", "s11 ", " s11 ", "series11", "apple watch 11", "s11\\t", "s11"],',
        ),
        (
            '                "models": {\n                    "10 Pro XL":',
            '                "models": {\n'
            '                    "11 Pro Fold": ["pixel 11 pro fold", "11 pro fold", "11 про фолд"],\n'
            '                    "11 Pro XL": ["pixel 11 pro xl", "11 pro xl", "11 про хл"],\n'
            '                    "11 Pro": ["pixel 11 pro", "пиксель 11 про", "11 про"],\n'
            '                    "11": ["pixel 11", "пиксель 11"],\n'
            '                    "10 Pro XL":',
        ),
        (
            '                "models": {\n                    "4": ["watch 4"],',
            '                "models": {\n'
            '                    "5": ["pixel watch 5", "watch 5", "пиксель вотч 5"],\n'
            '                    "4": ["watch 4"],',
        ),
        (
            '            "Pixel Watch": {\n                "aliases": ["pixel watch", "пиксель вотч", "часы pixel", "часы пиксель"],\n                "category": "Часы",\n                "models": {\n                    "5": ["pixel watch 5", "watch 5", "пиксель вотч 5"],\n                    "4": ["watch 4"],\n                    "3": ["watch 3"],\n                    "2": ["watch 2"]\n                }\n            },',
            '            "Pixel Watch": {\n                "aliases": ["pixel watch", "пиксель вотч", "часы pixel", "часы пиксель"],\n                "category": "Часы",\n                "models": {\n                    "5": ["pixel watch 5", "watch 5", "пиксель вотч 5"],\n                    "4": ["watch 4"],\n                    "3": ["watch 3"],\n                    "2": ["watch 2"]\n                }\n            },\n'
            '            "Pixel Tag": {\n'
            '                "aliases": ["pixel tag", "google pixel tag", "пиксель тег"],\n'
            '                "category": "Аксессуары",\n'
            '                "models": {}\n'
            '            },',
        ),
        (
            '    "Grey": ["серый", "grey", "gray"],\n    "Burgundy":',
            '    "Grey": ["серый", "grey", "gray"],\n'
            '    "Obsidian": ["obsidian", "обсидиан"],\n'
            '    "Frost": ["frost", "морозный"],\n'
            '    "Pistachio": ["pistachio", "фисташковый"],\n'
            '    "Hibiscus": ["hibiscus", "гибискус"],\n'
            '    "Olive": ["olive", "оливковый"],\n'
            '    "Fog": ["fog", "туман"],\n'
            '    "Canyon": ["canyon", "каньон"],\n'
            '    "Night Sky": ["night sky"],\n'
            '    "Star White": ["star white"],\n'
            '    "Burgundy":',
        ),
        (
            "    # iPhone Air = eSIM-only everywhere (including China)\n    if 'air' in model_lower:",
            "    # iPhone Duo и Air = eSIM-only во всех странах.\n    if 'duo' in model_lower:\n        return 'eSIM'\n    if 'air' in model_lower:",
        ),
    ],
)

patch_file(
    "parser_engine.py",
    [
        (
            "                if not re.search(r'(?i)\\biphone\\s*18\\b', lower_nom):",
            "                if not re.search(r'(?i)\\biphone\\s*(?:18|duo)\\b', lower_nom):",
        ),
    ],
)

patch_file(
    "parser_module.py",
    [
        (
            "_SKIP_TOKENS = {'usb', 'usb-c', 'usbc', 'type-c', 'anc', 'lightning', 'магсейф',",
            "_SKIP_TOKENS = {'usb', 'usb-c', 'usbc', 'type-c', 'anc', 'lightning', 'wireless',\n                'charging', 'case', 'беспроводная', 'беспроводной', 'магсейф',",
        ),
        (
            "    # CPO / refurbished / восстановленный — Б/У, не в прайс\n    if re.search(r'\\bcpo\\b|refurb|восстановл|реф\\b', low):\n        return None, \"CPO/восстановленный — не новый товар\"",
            "    # CPO / refurbished / восстановленный — Б/У, не в прайс\n    if re.search(r'\\bcpo\\b|refurb|восстановл|реф\\b', low):\n        return None, \"CPO/восстановленный — не новый товар\"\n"
            "    # Первый складной iPhone: только официальные памяти/цвета, eSIM worldwide.\n"
            "    if re.search(r'\\biphone\\s*duo\\b', low):\n"
            "        st = re.search(r'\\b(256|512)\\s*(?:gb|гб)?\\b', low) or re.search(r'\\b([12])\\s*(?:tb|тб)\\b', low)\n"
            "        if not st:\n"
            "            return None, \"iPhone Duo без объёма памяти\"\n"
            "        storage = st.group(1) + ('TB' if re.search(r'tb|тб', st.group(0)) else 'GB')\n"
            "        color = 'Night Sky' if 'night sky' in low else ('Star White' if re.search(r'star\\s*white|бел', low) else '')\n"
            "        return ' '.join(p for p in ('iPhone Duo', storage, color, 'eSIM') if p), None",
        ),
        (
            "    if re.fullmatch(r'iphone 18(?: pro(?: max)?| plus| mini| air)?', low.strip()):\n        return True",
            "    if re.fullmatch(r'iphone 18(?: pro(?: max)?| plus| mini| air)?', low.strip()):\n        return True\n"
            "    if re.fullmatch(r'iphone duo|airpods 5(?: wireless)?|watch (?:series 12|ultra 4)', low.strip()):\n        return True",
        ),
        (
            "    if 'ultra' in low:\n        g = re.search(r'ultra\\s*(?:(3|iii)|(2|ii))', low)\n        model = 'Ultra 3' if (g and g.group(1)) else ('Ultra 2' if (g and g.group(2)) else 'Ultra')",
            "    if 'ultra' in low:\n        g = re.search(r'ultra\\s*([1-9])', low)\n        model = f\"Ultra {g.group(1)}\" if g else 'Ultra'",
        ),
        (
            "        known = {'airpods', 'earpods', 'apple', 'max', 'pro', '2', '3', '4'} | _SKIP_TOKENS",
            "        known = {'airpods', 'earpods', 'apple', 'max', 'pro', '2', '3', '4', '5'} | _SKIP_TOKENS",
        ),
        (
            "    elif '4' in tokset:\n        canon = 'AirPods 4 ANC' if 'anc' in tokset else 'AirPods 4'",
            "    elif '5' in tokset:\n        wireless = bool(re.search(r'wireless|беспровод', low))\n        canon = 'AirPods 5 Wireless' if wireless else 'AirPods 5'\n    elif '4' in tokset:\n        canon = 'AirPods 4 ANC' if 'anc' in tokset else 'AirPods 4'",
        ),
        (
            "    # Крипта — данные мониторинга (курсы/обмен), НЕ товар магазина электроники.",
            "    # iPhone Duo официально поступает в продажу 23.10.2026. До этой даты\n"
            "    # поддерживаем модель в каталоге, но не публикуем цены предзаказов.\n"
            "    if 'iphone duo' in low:\n"
            "        from datetime import date as _date\n"
            "        if _date.today() < _date(2026, 10, 23):\n"
            "            return \"suspicious\", \"iPhone Duo: продажи начинаются 23.10.2026\"\n\n"
            "    # Крипта — данные мониторинга (курсы/обмен), НЕ товар магазина электроники.",
        ),
    ],
)

print(f"Added official 2026 Apple and Google devices. Backup: {BACKUP}")
