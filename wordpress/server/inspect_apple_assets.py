import re
import urllib.request

PAGES = {
    'mac-air': 'https://www.apple.com/shop/buy-mac/macbook-air',
    'mac-pro': 'https://www.apple.com/shop/buy-mac/macbook-pro',
    'ipad-air': 'https://www.apple.com/shop/buy-ipad/ipad-air',
    'ipad-pro': 'https://www.apple.com/shop/buy-ipad/ipad-pro',
    'airpods': 'https://www.apple.com/shop/buy-airpods',
}
for group, url in PAGES.items():
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    page = urllib.request.urlopen(request, timeout=25).read().decode('utf-8', 'ignore')
    names = sorted(set(re.findall(r'"imageName":"([^"]+)"', page)))
    print('\n', group, len(names))
    for name in names:
        if group == 'mac-air' and name.startswith(('mba13-', 'mba15-')) and ('select' in name or 'hero' in name):
            print(name)
        if group == 'mac-pro' and name.startswith(('mbp14-', 'macbook-pro-14-')) and ('select' in name or 'hero' in name):
            print(name)
        if group == 'ipad-air' and name.startswith(('ipad-air-11-', 'ipad-air-13-')) and ('select' in name or 'hero' in name):
            print(name)
        if group == 'ipad-pro' and name.startswith(('ipad-pro-11-', 'ipad-pro-13-')) and ('select' in name or 'hero' in name):
            print(name)
        if group == 'airpods' and name.startswith(('airpods-', 'airpod-')) and ('select' in name or 'hero' in name):
            print(name)
