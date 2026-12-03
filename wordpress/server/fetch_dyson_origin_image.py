"""Fetch exact Dyson Supersonic Origin Black/Nickel product photo."""
import html.parser
import json
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())
page='https://www.dyson.com/support/journey/tools/search.475605-01'
headers={'User-Agent':'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36'}
source=urllib.request.urlopen(urllib.request.Request(page,headers=headers),timeout=25).read().decode('utf-8','ignore')
if 'Dyson Supersonic™ Origin hair dryer (Black/Nickel)' not in source:raise RuntimeError('Model or color not confirmed')
class Images(html.parser.HTMLParser):
    def __init__(self):super().__init__();self.images=[]
    def handle_starttag(self,tag,attrs):
        if tag=='img':self.images.append(dict(attrs))
parser=Images();parser.feed(source)
url=next((d.get('data-src') or d.get('src') for d in parser.images if d.get('alt')=='Dyson Supersonic™ Origin hair dryer (Black/Nickel)' and '475605-01' in (d.get('data-src') or d.get('src') or '')),None)
if not url:raise RuntimeError('Exact official photo not found')
url=url.split('?')[0]+'?wid=1200&fit=constrain'
response=urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=25)
data=response.read()
if not data.startswith(b'\xff\xd8') or len(data)<15000:raise RuntimeError('Invalid official photo')
filename='dyson-supersonic-origin-black-nickel.jpg'
(root/filename).write_bytes(data)
mapping.setdefault('Dyson Supersonic HD08 Origin',{})['black-nickel']={'file':filename,'source':url,'match':['Black/Nickel']}
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
print('OK',len(data))
