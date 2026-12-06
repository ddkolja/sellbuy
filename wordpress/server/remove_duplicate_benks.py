"""Remove generic Benks launch row now covered by the exact supplier case SKU."""
import json
import os
import shutil
import tempfile
from pathlib import Path

path = Path('/root/pricebot/launch_catalog.json')
data = json.loads(path.read_text())
target = ['Аксессуары', 'Benks', 'Benks Knight Air C1']
if target not in data['positions']:
    print('already removed')
else:
    if data['positions'][-1] != target:
        raise RuntimeError('Unexpected catalog order')
    shutil.copy2(path, path.with_name(path.name + '.bak-20261029-cases'))
    data['positions'].remove(target)
    fd, temporary = tempfile.mkstemp(prefix='.launch-catalog-', suffix='.json', dir=path.parent)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
    os.replace(temporary, path)
    print('removed duplicate', target)
