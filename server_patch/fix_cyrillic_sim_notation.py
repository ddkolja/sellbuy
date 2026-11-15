from pathlib import Path
from datetime import datetime
import shutil

p = Path("/root/sellbuybot/parser_module.py")
backup = Path("/root/sellbuybot-backups") / (
    "iphone18-cyrillic-sim-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".py"
)
backup.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(p, backup)
s = p.read_text(encoding="utf-8")

anchor = """    low = re.sub(r'\\b([12])\\s*(?:tbgb|tn|tt|t)\\b', r'\\1tb', low)
    low = re.sub(r'[():]', ' ', low)
"""
replacement = """    low = re.sub(r'\\b([12])\\s*(?:tbgb|tn|tt|t)\\b', r'\\1tb', low)
    # Смешанная кириллица/латиница в пометках SIM: «сим+есим», «1cим+eCим».
    low = re.sub(r'\\b(?:1)?[сc]им\\s*\\+\\s*[еe][сc]им\\b', 'sim + esim', low)
    low = re.sub(r'\\b[еe][сc]им\\b', 'esim', low)
    low = re.sub(r'\\b2[сc]им\\b', '2sim', low)
    low = re.sub(r'\\b(?:1)?[сc]им\\b', 'sim', low)
    low = re.sub(r'[():]', ' ', low)
"""
if anchor not in s:
    raise SystemExit("target not found")
p.write_text(s.replace(anchor, replacement, 1), encoding="utf-8")
print(backup)
