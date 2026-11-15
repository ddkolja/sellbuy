from datetime import datetime
from pathlib import Path
import shutil


ROOT = Path("/root/sellbuybot")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = Path(f"/root/sellbuybot-backups/iphone18-{STAMP}")
BACKUP.mkdir(parents=True, exist_ok=True)


def patch_file(name: str, replacements: list[tuple[str, str]]) -> None:
    path = ROOT / name
    shutil.copy2(path, BACKUP / name)
    text = path.read_text(encoding="utf-8")
    for old, new in replacements:
        count = text.count(old)
        if count != 1:
            raise RuntimeError(f"{name}: expected exactly one occurrence, got {count}: {old!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


patch_file(
    "dictionaries.py",
    [
        (
            '                "models": {\n                    "17 Pro Max":',
            '                "models": {\n'
            '                    "18 Pro Max": ["18 pro max", "18promax", "18пм", "18 про макс", "18pm", "18 промакс"],\n'
            '                    "18 Pro": ["18 pro", "18pro", "18 про", "18p"],\n'
            '                    "18 Plus": ["18 plus", "18 плюс", "18+"],\n'
            '                    "18 Air": ["18 air", "18 эир"],\n'
            '                    "18": ["iphone 18", "iphone18", "айфон 18"],\n'
            '                    "17 Pro Max":',
        ),
        (
            '                "colors": {\n                    "17 Pro Max":',
            '                "colors": {\n'
            '                    "18 Pro Max": ["Black", "Burgundy", "Glacier", "Blue", "Silver"],\n'
            '                    "18 Pro": ["Black", "Burgundy", "Glacier", "Blue", "Silver"],\n'
            '                    "18 Air": ["Black", "White", "Blue", "Gold"],\n'
            '                    "18": ["Black", "White", "Blue", "Burgundy", "Glacier"],\n'
            '                    "17 Pro Max":',
        ),
        (
            '    "Grey": ["серый", "grey", "gray"],\n    "Slate":',
            '    "Grey": ["серый", "grey", "gray"],\n'
            '    "Burgundy": ["burgundy", "бургунди", "бордовый"],\n'
            '    "Glacier": ["glacier", "ледниковый"],\n'
            '    "Slate":',
        ),
        (
            "_IP = r'17|16|15|14|13|12|11'  # все поддерживаемые номера iPhone",
            "_IP = r'18|17|16|15|14|13|12|11'  # все поддерживаемые номера iPhone",
        ),
        (
            "        for gen in ['14', '15', '16', '17']:",
            "        for gen in ['14', '15', '16', '17', '18']:",
        ),
        (
            "        for gen in ['17', '16', '15', '14', '13', '12', '11', 'xr', 'xs']:",
            "        for gen in ['18', '17', '16', '15', '14', '13', '12', '11', 'xr', 'xs']:",
        ),
        (
            "        if '17' in model_lower and '17e' not in model_lower:",
            "        if any(g in model_lower for g in ('17', '18')) and not any(e in model_lower for e in ('17e', '18e')):",
        ),
    ],
)

patch_file(
    "parser_engine.py",
    [
        (
            "    km = re.search(r'[-–—]\\s*(\\d{2,3})\\s*$', line.strip())",
            "    km = re.search(r'[-–—]\\s*(\\d{2,3})\\s*(?:[тtкk]\\.?|тыс\\.?)?\\s*$', line.strip(), re.IGNORECASE)",
        ),
        (
            "    if '1' in sim_lower and 'e' in sim_lower and 'sim' in sim_lower:\n        return 'SIM + eSIM'",
            "    if re.search(r'\\bsim\\s*[-+]\\s*e\\s*sim\\b', sim_lower):\n        return 'SIM + eSIM'\n"
            "    if '1' in sim_lower and 'e' in sim_lower and 'sim' in sim_lower:\n        return 'SIM + eSIM'",
        ),
        (
            "sim_match = re.search(r'(e[\\s-]?sim|esim|е\\s*sim|\\d*\\s*sim\\s*\\+\\s*e?\\s*sim|2\\s*sim|dual\\s*sim|2sim|1\\s*sim)',",
            "sim_match = re.search(r'(\\d*\\s*sim\\s*[-+]\\s*e?\\s*sim|e[\\s-]?sim|esim|е\\s*sim|2\\s*sim|dual\\s*sim|2sim|1\\s*sim)',",
        ),
        (
            "name_clean = re.sub(r'(?i)(?:e[\\s-]?sim|esim|е\\s*sim|\\d*\\s*sim\\s*\\+\\s*e?\\s*sim|2\\s*sim|dual\\s*sim|2sim|1\\s*sim|",
            "name_clean = re.sub(r'(?i)(?:\\d*\\s*sim\\s*[-+]\\s*e?\\s*sim|e[\\s-]?sim|esim|е\\s*sim|2\\s*sim|dual\\s*sim|2sim|1\\s*sim|",
        ),
    ],
)

patch_file(
    "parser_module.py",
    [
        (
            "            and 'iphone' not in n.lower() and re.search(r'\\b1[3-7]\\b', n):",
            "            and 'iphone' not in n.lower() and re.search(r'\\b1[3-8]\\b', n):",
        ),
        (
            "        n = re.sub(r'\\b(1[3-7]\\b)', r'iPhone \\1', n, count=1)",
            "        n = re.sub(r'\\b(1[3-8]\\b)', r'iPhone \\1', n, count=1)",
        ),
        (
            "    low = re.sub(r'\\b1[1-7](?:e)?(?:/\\s*(?:1[1-7]e?|air|pro|max))+\\b', ' ', low)",
            "    low = re.sub(r'\\biphone\\s*(1[1-8])', r'iphone \\1', low)\n"
            "    low = re.sub(r'\\b(1[1-8])\\s*pro\\s*max\\b', r'\\1 pro max', low)\n"
            "    low = re.sub(r'\\b(1[1-8])\\s*pro\\b', r'\\1 pro', low)\n"
            "    low = re.sub(r'\\b1[1-8](?:e)?(?:/\\s*(?:1[1-8]e?|air|pro|max))+\\b', ' ', low)",
        ),
        (
            "        m = re.fullmatch(r'(1[1-7])(e)?', t)",
            "        m = re.fullmatch(r'(1[1-8])(e)?', t)",
        ),
        (
            "    'cosmic', 'coral', 'sierra', 'alpine',\n}",
            "    'cosmic', 'coral', 'sierra', 'alpine', 'burgundy', 'glacier',\n}",
        ),
        (
            "    if 'mac mini' in low and re.search(r'\\besim\\b|pro\\s+max|\\b1[1-7]\\s+pro\\b', low):",
            "    if 'mac mini' in low and re.search(r'\\besim\\b|pro\\s+max|\\b1[1-8]\\s+pro\\b', low):",
        ),
        (
            "    low = re.sub(r'\\b\\d\\s*pack\\b', ' ', base.lower())   # «4 pack» — количество",
            "    low = re.sub(r'\\b\\d\\s*pack\\b', ' ', base.lower())   # «4 pack» — количество\n"
            "    # AppleDB может отставать от свежего поколения в дни старта продаж.\n"
            "    # Разрешаем только строго канонические модели iPhone 18.\n"
            "    if re.fullmatch(r'iphone 18(?: pro(?: max)?| plus| mini| air)?', low.strip()):\n"
            "        return True",
        ),
    ],
)

print(f"Patched iPhone 18 support. Backup: {BACKUP}")
