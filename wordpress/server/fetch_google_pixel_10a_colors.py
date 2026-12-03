"""Fetch exact Pixel 10a finish renders from Google Store tech specs."""
import json
import re
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())
page='https://store.google.com/us/product/pixel_10a_specs?hl=en-US'
headers={'User-Agent':'Mozilla/5.0'}
source=urllib.request.urlopen(urllib.request.Request(page,headers=headers),timeout=25).read().decode('utf-8','ignore')
for color in ('Berry','Fog','Obsidian'):
    marker='alt="Pixel 10a in '+color+'."'
    position=source.find(marker)
    if position<0:raise RuntimeError('No exact Google finish: '+color)
    picture=source[source.rfind('<picture',0,position):position]
    urls=re.findall(r'srcset="(https://lh3\.googleusercontent\.com/[^," ]+)',picture)
    if not urls:raise RuntimeError('No Google photo for '+color)
    url=urls[0]
    response=urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=25)
    data=response.read()
    if data.startswith(b'RIFF') and b'WEBP' in data[:20]:ext='webp'
    elif data.startswith(b'\xff\xd8'):ext='jpg'
    elif data.startswith(b'\x89PNG'):ext='png'
    else:raise RuntimeError('Invalid Google photo for '+color)
    if len(data)<15000:raise RuntimeError('Too small: '+color)
    filename='google-pixel-10a-'+color.lower()+'.'+ext
    (root/filename).write_bytes(data)
    mapping.setdefault('Google Pixel 10a',{})[color.lower()]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data),ext)
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
