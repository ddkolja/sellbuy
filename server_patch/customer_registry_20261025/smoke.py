from novelty_reader import read_iphone_candidates
from bot_usage_reader import read_customer_registry
import importlib.util
s=importlib.util.spec_from_file_location('routing', '/root/pricebot/request_routing.py')
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)
out=read_iphone_candidates(m.catalog_positions())
print('catalog',len(out['catalog_models']),'candidates',len(out['candidates']),'missing',sum(not x['in_catalog'] for x in out['candidates']))
print('duo',[(x['model'],x['in_catalog']) for x in out['candidates'] if 'Duo' in x['model']])
users=read_customer_registry()
print('profiles',len(users['customers']),'requests',len(users['requests']))
