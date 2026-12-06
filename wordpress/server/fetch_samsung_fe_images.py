"""Fetch manufacturer gallery renders for exact Galaxy S26 FE colors."""
import json
import re
import urllib.request
from pathlib import Path

root=Path('/opt/veranda-shop/images')
mapping_file=root/'mapping.json'
mapping=json.loads(mapping_file.read_text())
pages={
 'Graphite':'https://www.samsung.com/uk/smartphones/galaxy-s/galaxy-s26-fe-graphite-256gb-sm-s741bzkgeub/',
 'Pistachio':'https://www.samsung.com/uk/smartphones/galaxy-s/galaxy-s26-fe-pistachio-128gb-sm-s741blgdeub/',
 'Blueberry':'https://www.samsung.com/fr/smartphones/galaxy-s/galaxy-s26-fe-blueberry-256gb-sm-s741bzvgeub/',
}
for color,page in pages.items():
    request=urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'})
    source=urllib.request.urlopen(request,timeout=30).read().decode('utf-8','ignore')
    candidates=re.findall(r'https://images\.samsung\.com/is/image/samsung/p6pim/[^"<> ]+/gallery/[^"<> ]+?-thumb-\d+',source)
    code={'Graphite':'sm-s741bzk','Pistachio':'sm-s741blg','Blueberry':'sm-s741bzv'}[color]
    url=next((x for x in candidates if code in x.lower()),None)
    if not url: raise RuntimeError(f'No exact Samsung image for {color}')
    url+='?$PD_GALLERY_L_JPG$'
    data=urllib.request.urlopen(url,timeout=25).read()
    if not data.startswith(b'\xff\xd8\xff') or len(data)<10000: raise RuntimeError(f'Bad image: {color}')
    filename='galaxy-s26-fe-'+color.lower()+'.jpg'
    (root/filename).write_bytes(data)
    mapping.setdefault('Galaxy S26 FE',{})[color.lower()]={'file':filename,'source':url,'match':[color]}
    print('OK',color,len(data))
mapping_file.write_text(json.dumps(mapping,ensure_ascii=False,indent=2))
