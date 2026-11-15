from pathlib import Path
from datetime import datetime
import shutil

p = Path("/root/sellbuybot/parser_module.py")
backup = Path("/root/sellbuybot-backups") / (
    "iphone18-supplier-notation-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".py"
)
backup.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(p, backup)

s = p.read_text(encoding="utf-8")
anchor = """    low = re.sub(r'\\bруб(?:лей|ля|ль|\\.)?\\b', ' ', low)
    low = re.sub(r'\\s+', ' ', low).strip()
"""
replacement = """    low = re.sub(r'\\bруб(?:лей|ля|ль|\\.)?\\b', ' ', low)
    # Служебные обозначения поставщиков не являются частью модели:
    # «неактив» = аппарат не активирован, «выдача 14:30» = время отгрузки.
    low = re.sub(r'\\b(?:неактив\\w*|no\\s+active|not\\s+active)\\b', ' ', low)
    low = re.sub(r'\\bвыдача\\s+\\d{1,2}:\\d{2}\\b', ' ', low)
    low = re.sub(r'\\b(?:usa|продам|за)\\b', ' ', low)
    # Частые опечатки именно в новых прайсах iPhone 18.
    low = re.sub(r'\\b(?:glaicer|gracier|glaces)\\b', 'glacier', low)
    low = re.sub(r'\\bblurgundy\\b', 'burgundy', low)
    low = re.sub(r'\\b([12])\\s*(?:tbgb|tn|tt|t)\\b', r'\\1tb', low)
    low = re.sub(r'[():]', ' ', low)
    low = re.sub(r'\\s+', ' ', low).strip()
"""
if anchor not in s:
    raise SystemExit("target not found")
p.write_text(s.replace(anchor, replacement, 1), encoding="utf-8")
print(backup)
