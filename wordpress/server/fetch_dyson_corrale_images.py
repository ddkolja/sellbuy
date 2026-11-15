"""Fetch color-exact Corrale CoolShine primary photos from Dyson product pages."""
import html.parser
import json
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())

class Images(html.parser.HTMLParser):
    def __init__(self): super().__init__();self.images=[]
    def handle_starttag(self,tag,attrs):
        if tag=='img':self.images.append(dict(attrs))

for color,slug,code in [('Ceramic Pink','ceramic-pink','600086-01'),('Jasper Plum','jasper-plum','600108-01')]:
    page='https://www.dyson.com/hair-care/hair-straighteners/corrale-coolshine/'+slug
    headers={'User-Agent':'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36'}
    source=urllib.request.urlopen(urllib.request.Request(page,headers=headers),timeout=25).read().decode('utf-8','ignore')
    if color.lower() not in source.lower():raise RuntimeError('Color not verified: '+color)
    parser=Images();parser.feed(source)
    urls=[d.get('data-src') or d.get('src') for d in parser.images]
    url=next((u for u in urls if u and '/products/primary/'+code+'.png' in u),None)
    if not url:raise RuntimeError('Primary photo not found: '+color)
    url+='?wid=1200&fit=constrain'
    response=urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=25)
    data=response.read()
    if not data.startswith(b'\xff\xd8') or len(data)<15000:raise RuntimeError('Bad Dyson photo: '+color)
    filename='dyson-corrale-coolshine-'+slug+'.jpg'
    (root/filename).write_bytes(data)
    mapping.setdefault('Dyson Corrale CoolShine',{})[slug]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
