from datetime import datetime
from pathlib import Path
import shutil
import sqlite3


ROOT = Path("/root/sellbuybot")
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = Path(f"/root/sellbuybot-backups/model-storage-price-{STAMP}")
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
    "parser_engine.py",
    [
        (
            "    for m in reversed(matches):\n        val = int(m.group(1).replace('.', '').replace(' ', '').replace('\\xa0', ''))",
            "    for m in reversed(matches):\n"
            "        raw_num = m.group(1).replace('\\xa0', ' ')\n"
            "        # Модель + память без цены: «Pixel 11 256 Obsidian» не 11 256 ₽.\n"
            "        # Пропускаем только характерную пару поколения и объёма памяти,\n"
            "        # когда перед ней нет тире и после неё нет знака валюты.\n"
            "        parts = raw_num.split()\n"
            "        if (m.group(0)[0].isspace() and len(parts) == 2\n"
            "                and parts[0].isdigit() and int(parts[0]) <= 20\n"
            "                and parts[1] in {'32', '64', '128', '256', '512'}\n"
            "                and not re.match(r'\\s*(?:₽|руб|р\\b)', line[m.end():], re.IGNORECASE)):\n"
            "            continue\n"
            "        val = int(m.group(1).replace('.', '').replace(' ', '').replace('\\xa0', ''))",
        ),
    ],
)

patch_file(
    "dictionaries.py",
    [
        (
            '    "Obsidian": ["obsidian", "обсидиан"],',
            '    "Obsidian": ["obsidian", "obisdian", "обсидиан"],',
        ),
    ],
)

patch_file(
    "parser_module.py",
    [
        (
            "    s = name or ''\n    # все эмодзи/пиктограммы",
            "    s = name or ''\n"
            "    s = re.sub(r'\\bobisdian\\b', 'Obsidian', s, flags=re.I)\n"
            "    # все эмодзи/пиктограммы",
        ),
    ],
)

db_path = ROOT / "database.db"
shutil.copy2(db_path, BACKUP / "database.db")
db = sqlite3.connect(db_path)
cur = db.execute(
    "DELETE FROM parser_items WHERE supplier=? AND lower(full_name)=? AND supplier_price=?",
    ("Новые устройства — свежие продажи", "google pixel obisdian", 11256),
)
db.commit()
db.close()

print(f"Fixed model/storage false prices; removed {cur.rowcount} bad row(s). Backup: {BACKUP}")
