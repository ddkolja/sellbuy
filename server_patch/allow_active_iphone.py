from pathlib import Path
from datetime import datetime
import shutil

p = Path("/root/sellbuybot/parser_module.py")
backup = Path("/root/sellbuybot-backups") / (
    "parser-module-active-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".py"
)
backup.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(p, backup)

s = p.read_text(encoding="utf-8")
old = "if t in ('apple', 'iphone', 'new', 'оригинал', 'original'):"
new = "if t in ('apple', 'iphone', 'new', 'оригинал', 'original', 'active'):"
if old not in s:
    raise SystemExit("target not found")
p.write_text(s.replace(old, new, 1), encoding="utf-8")
print(backup)
