from datetime import datetime
from pathlib import Path
import shutil


path = Path("/root/sellbuybot/parser_engine.py")
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
backup = Path(f"/root/sellbuybot-backups/iphone18-sim-{stamp}")
backup.mkdir(parents=True, exist_ok=True)
shutil.copy2(path, backup / path.name)

text = path.read_text(encoding="utf-8")
old = '''            if cat == "Смартфоны" and brand == "Apple" and not formatted_sim:
                # Обязательно тип SIM-карты для iPhone
                continue
'''
new = '''            if cat == "Смартфоны" and brand == "Apple" and not formatted_sim:
                # Для iPhone 18 в первые дни продаж поставщики часто не пишут SIM.
                # Сохраняем такой товар как вариант без указанного типа, не выдумывая его.
                if not re.search(r'(?i)\\biphone\\s*18\\b', lower_nom):
                    continue
'''
count = text.count(old)
if count != 1:
    raise RuntimeError(f"Expected one iPhone SIM gate, got {count}")
path.write_text(text.replace(old, new), encoding="utf-8")
print(f"Allowed unspecified SIM for iPhone 18. Backup: {backup}")
