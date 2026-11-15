"""Correct case navigation groups while keeping original supplier SKU and names."""
import json
import shutil
from collections import defaultdict
from pathlib import Path
from case_catalog import _device

path = Path('/root/pricebot/case_catalog.json')
data = json.loads(path.read_text())
groups = defaultdict(list)
for old in data['groups']:
    for item in old['variants']:
        groups[(old['brand'], 'Чехлы для ' + _device(item['name']))].append(item)
result = [{"brand": brand, "model": model,
           "variants": sorted(items, key=lambda x: x['name'].casefold())}
          for (brand, model), items in sorted(groups.items())]
assert sum(len(g['variants']) for g in result) == 236
shutil.copy2(path, path.with_name(path.name + '.bak-20261028-regroup'))
data['groups'] = result
path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
print('groups', len(result), 'items', sum(len(g['variants']) for g in result))
