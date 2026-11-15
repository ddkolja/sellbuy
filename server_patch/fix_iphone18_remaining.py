from datetime import datetime
from pathlib import Path
import shutil


ROOT = Path("/root/sellbuybot")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = Path(f"/root/sellbuybot-backups/iphone18-remaining-{STAMP}")
BACKUP.mkdir(parents=True, exist_ok=True)


def patch_file(name: str, replacements: list[tuple[str, str, int]]) -> None:
    path = ROOT / name
    shutil.copy2(path, BACKUP / name)
    text = path.read_text(encoding="utf-8")
    for old, new, expected in replacements:
        count = text.count(old)
        if count != expected:
            raise RuntimeError(f"{name}: expected {expected} occurrence(s), got {count}: {old!r}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


patch_file(
    "parser_engine.py",
    [
        (
            "    km = re.search(r'[-–—]\\s*(\\d{2,3})\\s*$', line.strip())",
            "    km = re.search(r'[-–—]\\s*(\\d{2,3})\\s*(?:[тtкk]\\.?|тыс\\.?)?\\s*$', line.strip(), re.IGNORECASE)",
            1,
        ),
        (
            "    if '1' in sim_lower and 'e' in sim_lower and 'sim' in sim_lower:\n        return 'SIM + eSIM'",
            "    if re.search(r'\\bsim\\s*[-+]\\s*e\\s*sim\\b', sim_lower):\n        return 'SIM + eSIM'\n"
            "    if '1' in sim_lower and 'e' in sim_lower and 'sim' in sim_lower:\n        return 'SIM + eSIM'",
            1,
        ),
        (
            r"\d*\s*sim\s*\+\s*e?\s*sim",
            r"\d*\s*sim\s*[-+]\s*e?\s*sim",
            2,
        ),
        (
            r"(e[\s-]?sim|esim|е\s*sim|\d*\s*sim\s*[-+]\s*e?\s*sim|",
            r"(\d*\s*sim\s*[-+]\s*e?\s*sim|e[\s-]?sim|esim|е\s*sim|",
            1,
        ),
    ],
)

patch_file(
    "parser_module.py",
    [
        (
            "            and 'iphone' not in n.lower() and re.search(r'\\b1[3-7]\\b', n):",
            "            and 'iphone' not in n.lower() and re.search(r'\\b1[3-8]\\b', n):",
            1,
        ),
        (
            "        n = re.sub(r'\\b(1[3-7]\\b)', r'iPhone \\1', n, count=1)",
            "        n = re.sub(r'\\b(1[3-8]\\b)', r'iPhone \\1', n, count=1)",
            1,
        ),
        (
            "    low = re.sub(r'\\b1[1-7](?:e)?(?:/\\s*(?:1[1-7]e?|air|pro|max))+\\b', ' ', low)",
            "    low = re.sub(r'\\biphone\\s*(1[1-8])', r'iphone \\1', low)\n"
            "    low = re.sub(r'\\b(1[1-8])\\s*pro\\s*max\\b', r'\\1 pro max', low)\n"
            "    low = re.sub(r'\\b(1[1-8])\\s*pro\\b', r'\\1 pro', low)\n"
            "    low = re.sub(r'\\b1[1-8](?:e)?(?:/\\s*(?:1[1-8]e?|air|pro|max))+\\b', ' ', low)",
            1,
        ),
        (
            "        m = re.fullmatch(r'(1[1-7])(e)?', t)",
            "        m = re.fullmatch(r'(1[1-8])(e)?', t)",
            1,
        ),
        (
            "    'cosmic', 'coral', 'sierra', 'alpine',\n}",
            "    'cosmic', 'coral', 'sierra', 'alpine', 'burgundy', 'glacier',\n}",
            1,
        ),
        (
            "    if 'mac mini' in low and re.search(r'\\besim\\b|pro\\s+max|\\b1[1-7]\\s+pro\\b', low):",
            "    if 'mac mini' in low and re.search(r'\\besim\\b|pro\\s+max|\\b1[1-8]\\s+pro\\b', low):",
            1,
        ),
        (
            "    low = re.sub(r'\\b\\d\\s*pack\\b', ' ', base.lower())   # «4 pack» — количество",
            "    low = re.sub(r'\\b\\d\\s*pack\\b', ' ', base.lower())   # «4 pack» — количество\n"
            "    # AppleDB может отставать от свежего поколения в дни старта продаж.\n"
            "    # Разрешаем только строго канонические модели iPhone 18.\n"
            "    if re.fullmatch(r'iphone 18(?: pro(?: max)?| plus| mini| air)?', low.strip()):\n"
            "        return True",
            1,
        ),
    ],
)

print(f"Patched remaining iPhone 18 parser rules. Backup: {BACKUP}")
