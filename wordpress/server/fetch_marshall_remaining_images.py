"""Fetch exact Emberton III Cream and Sage product tile images from Marshall."""
import html
import json
import re
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())
page='https://www.marshall.com/pa/en/speakers'
source=urllib.request.urlopen(urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'}),timeout=25).read().decode('utf-8','ignore')
for color,pid,expected in [
    ('Cream','1006885','emberton-iii-cream-front-desktop.jpeg'),
    ('Sage','1007861','emberton_iii_sage_tile-standard-hybrid.jpeg'),
]:
    tile=re.search(r'<a[^>]+href="/pa/en/product/emberton-iii\?pid='+pid+r'"[^>]*>(.*?)</a>',source,re.S)
    if not tile or 'EMBERTON III '+color.upper() not in tile.group(0):
        raise RuntimeError('No exact Marshall tile: '+color)
    urls=re.findall(r'https://images\.ctfassets\.net/[^" ]+'+re.escape(expected),tile.group(1))
    if not urls: raise RuntimeError('No exact Marshall photo: '+color)
    url=html.unescape(urls[0])+'?w=1200&fm=jpg&q=90'
    data=urllib.request.urlopen(url,timeout=25).read()
    if not data.startswith(b'\xff\xd8') or len(data)<20000: raise RuntimeError('Bad Marshall photo: '+color)
    filename='marshall-emberton-iii-'+color.lower()+'.jpg'
    (root/filename).write_bytes(data)
    mapping.setdefault('Marshall Emberton III',{})[color.lower()]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
