from datetime import datetime
from pathlib import Path
import shutil


ROOT = Path("/root/sellbuybot")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = Path(f"/root/sellbuybot-backups/realtime-freshness-{STAMP}")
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
    "main.py",
    [
        (
            '''                confirmed_at = (
                    message.date.isoformat()
                    if getattr(message, "date", None)
                    else None
                )''',
            '''                from price_freshness import message_timestamp
                confirmed_at = message_timestamp(message)''',
        ),
    ],
)

patch_file(
    "parser_module.py",
    [
        (
            "    low = re.sub(r'[()\\[\\],]', ' ', low)",
            "    low = re.sub(r'[()\\[\\],!?]', ' ', low)",
        ),
        (
            "    # «17/17E/Air 17e» — заголовок-раздел приклеился к товару: берём часть",
            "    # Частые русские цвета и хвост валюты приводим к канону до разбора токенов.\n"
            "    low = re.sub(r'^\\s*\\d+\\s+(?=iphone\\b)', '', low)\n"
            "    for pat, repl in (\n"
            "        (r'\\bч[её]рн\\w*', 'black'), (r'\\bбел\\w*', 'white'),\n"
            "        (r'\\bголуб\\w*|\\bсин\\w*', 'blue'),\n"
            "        (r'\\bбургунд\\w*|\\bбордов\\w*', 'burgundy'),\n"
            "        (r'\\bсеребр\\w*', 'silver'),\n"
            "    ):\n"
            "        low = re.sub(pat, repl, low)\n"
            "    low = re.sub(r'\\bруб(?:лей|ля|ль|\\.)?\\b', ' ', low)\n"
            "    low = re.sub(r'\\s+', ' ', low).strip()\n"
            "    # «17/17E/Air 17e» — заголовок-раздел приклеился к товару: берём часть",
        ),
    ],
)

print(f"Fixed realtime timestamps and iPhone name cleanup. Backup: {BACKUP}")
