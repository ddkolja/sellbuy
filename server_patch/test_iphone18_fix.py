import sys

sys.path.insert(0, "/root/sellbuybot")

from dictionaries import BRANDS, get_iphone_sim_type
from parser_engine import _extract_price, _format_sim_type, parse_pricelist
from parser_module import _appledb_known, _canon_iphone, _quality_verdict


models = BRANDS["Apple"]["products"]["iPhone"]["models"]
assert "18 Pro Max" in models
assert _extract_price("iPhone 18 Pro Max 256GB Glacier - 194т.")[1] == 194000
assert _extract_price("iPhone 18 Pro 512GB Burgundy - 199 тыс.")[1] == 199000
assert _format_sim_type("Sim-ESIM") == "SIM + eSIM"
assert get_iphone_sim_type("18 Pro Max", "US") == "eSIM"

canon, reason = _canon_iphone("iphone18promax 1tb burgundy sim + esim")
assert reason is None, reason
assert canon == "iPhone 18 Pro Max 1TB Burgundy SIM + eSIM", canon
assert _appledb_known("iPhone 18 Pro Max") is True
assert _quality_verdict("Apple", "Телефоны", canon, 399990) == ("clean", "")

items = parse_pricelist(
    "iPhone 18 Pro Max 1TB Black Sim-ESIM 399.990₽\n"
    "iPhone 18 Pro Max 256GB Burgundy (1 Sim + E Sim) - 299.990 рублей"
)
assert len(items) == 2, items
assert items[0]["price"] == 399990, items[0]
assert items[0]["product"].endswith("SIM + eSIM"), items[0]
assert items[1]["price"] == 299990, items[1]
assert items[1]["product"].endswith("SIM + eSIM"), items[1]

print("iPhone 18 regression tests: OK")
for item in items:
    print(item)
