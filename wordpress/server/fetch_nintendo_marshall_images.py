"""Fetch verified exact-variant product images from Nintendo and Marshall."""
import html
import json
import re
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())

items=[
    ('Nintendo Switch 2','black','https://www.nintendo.com/us/store/products/nintendo-switch-2-system-123669/',
     '123669-nintendo-switch-2-package-front-2000x2000',['Nintendo Switch 2','Black']),
    ('Marshall Emberton III','black-and-brass','https://www.marshall.com/in/en/product/emberton-iii?color=black+and+brass',
     'emberton-iii-blackandbrass-front-desktop.jpeg',['Marshall Emberton III','Black and Brass']),
]
for model,color,page,expected,tokens in items:
    request=urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'})
    source=urllib.request.urlopen(request,timeout=20).read().decode('utf-8','ignore')
    metas=re.findall(r'<meta[^>]+(?:og:image|twitter:image)[^>]+>',source)
    urls=[]
    for tag in metas:
        match=re.search(r'content="([^"]+)"',tag)
        if match: urls.append(html.unescape(match.group(1)))
    url=next((u for u in urls if expected in u),None)
    if not url: raise RuntimeError(f'No exact manufacturer image: {model} {color}')
    response=urllib.request.urlopen(url,timeout=30)
    data=response.read()
    mime=response.headers.get_content_type()
    if data.startswith(b'\xff\xd8'): ext='jpg'
    elif data.startswith(b'\x89PNG'): ext='png'
    elif data.startswith(b'RIFF') and b'WEBP' in data[:20]: ext='webp'
    else: raise RuntimeError(f'Unsupported image: {mime} {url}')
    filename=model.lower().replace(' ','-')+'-'+color+'.'+ext
    (root/filename).write_bytes(data)
    mapping.setdefault(model,{})[color]={'file':filename,'source':url,'match':tokens}
    print('OK',model,color,len(data),mime)
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
