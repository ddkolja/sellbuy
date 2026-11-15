"""Fetch exact HERO13 and MAX2 product renders from GoPro's own shop."""
import html.parser
import json
import urllib.request
from pathlib import Path

root = Path('/opt/veranda-shop/images')
mapping_file = root / 'mapping.json'
mapping = json.loads(mapping_file.read_text())
products = [
    ('HERO13 Black', 'камера', 'hero13black/CHDHX-131-master.html',
     'GoPro HERO13 Black Action Camera'),
    ('HERO13 Black', 'Creator Edition',
     'hero13black/CHDHX-131-master.html?option-id=CHDFB-131-master',
     'GoPro HERO13 Black Creator Edition Action Camera'),
    ('MAX2', 'камера', 'max2/CHDHZ-311-master.html', 'MAX2 360 Camera Image 3'),
]

class Images(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.images=[]
    def handle_starttag(self, tag, attrs):
        if tag == 'img': self.images.append(dict(attrs))

for model, token, slug, alt in products:
    page = 'https://gopro.com/en/us/shop/cameras/buy/' + slug
    source = urllib.request.urlopen(urllib.request.Request(page, headers={'User-Agent':'Mozilla/5.0'}), timeout=20).read().decode('utf-8','ignore')
    parser = Images(); parser.feed(source)
    matches = [d['src'] for d in parser.images if d.get('alt') == alt
               and d.get('src','').startswith('https://static.gopro.com/')
               and 'gallery-1920' in d.get('src','')]
    if not matches:
        print('SKIP', model, token, 'no exact photo')
        continue
    url = matches[0]
    response = urllib.request.urlopen(url, timeout=25)
    content = response.read()
    mime = response.headers.get_content_type()
    if mime == 'image/webp' and content.startswith(b'RIFF'):
        ext = 'webp'
    elif mime == 'image/png' and content.startswith(b'\x89PNG'):
        ext = 'png'
    else:
        print('SKIP', model, token, mime)
        continue
    filename = model.lower().replace(' ','-') + '-' + token.lower().replace(' ','-') + '.' + ext
    (root / filename).write_bytes(content)
    mapping.setdefault(model,{})[token.lower().replace(' ','-')] = {
        'file':filename, 'source':url, 'match':[token],
    }
    print('OK',model,token,len(content))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
