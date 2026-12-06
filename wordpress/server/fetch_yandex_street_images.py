"""Fetch official Yandex Station Street images for each catalogue color."""
import json
import re
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())
page='https://alice.yandex.ru/station-street/'
source=urllib.request.urlopen(urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'}),timeout=25).read().decode('utf-8','ignore')
palette={'Black':'черный','Gray':'серый','Green':'зеленый','Orange':'оранжевый','Purple':'фиолетовый'}
for color,russian in palette.items():
    # The product card stores its own image URL and color description together.
    color_marker='"content":"Цвет: '+russian+'"'
    position=source.find(color_marker)
    if position<0: raise RuntimeError(f'No color card for {color}')
    nearby=source[max(0,position-1800):position]
    images=re.findall(r'"image":\{"url":"(https://avatars\.mds\.yandex\.net/get-lpc/[^\"]+/orig)"',nearby)
    if not images: raise RuntimeError(f'No exact Yandex Station Street image for {color}')
    url=images[-1]
    data=urllib.request.urlopen(url,timeout=25).read()
    if not data.startswith(b'\x89PNG') or len(data)<15000: raise RuntimeError(f'Bad image {color}')
    filename='yandex-street-'+color.lower()+'.png'
    (root/filename).write_bytes(data)
    mapping.setdefault('Яндекс Станция Стрит',{})[color.lower()]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
