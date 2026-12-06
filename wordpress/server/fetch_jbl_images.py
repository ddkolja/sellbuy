"""Fetch exact-color JBL PartyBox 330 product photos from JBL Canada."""
import html.parser
import json
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())

class Images(html.parser.HTMLParser):
    def __init__(self): super().__init__(); self.images=[]
    def handle_starttag(self,tag,attrs):
        if tag=='img': self.images.append(dict(attrs))

for color in ('Black','White'):
    page='https://ca.jbl.com/en_CA/PARTYBOX-330.html?dwvar_PARTYBOX-330_color='+color+'-AM-Current'
    source=urllib.request.urlopen(urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read().decode('utf-8','ignore')
    parser=Images();parser.feed(source)
    item=next((d for d in parser.images if d.get('alt','').startswith('JBL PartyBox 330 - '+color+' -') and d.get('alt','').endswith(' - Hero')),None)
    if not item: raise RuntimeError(f'No exact JBL photo for {color}')
    url=item['src'].replace('sw=537','sw=1200')
    data=urllib.request.urlopen(url,timeout=25).read()
    if not data.startswith(b'\x89PNG') or len(data)<20000: raise RuntimeError(f'Invalid JBL image for {color}')
    filename='jbl-partybox-330-'+color.lower()+'.png'
    (root/filename).write_bytes(data)
    mapping.setdefault('JBL PartyBox 330',{})[color.lower()]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
