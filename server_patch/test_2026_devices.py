import sys

sys.path.insert(0, "/root/sellbuybot")

from dictionaries import BRANDS, get_iphone_sim_type
from parser_engine import parse_pricelist
from parser_module import _appledb_known, _canonicalize_name, _quality_verdict


assert "11 Pro Fold" in BRANDS["Google"]["products"]["Pixel"]["models"]
assert "5" in BRANDS["Google"]["products"]["Pixel Watch"]["models"]
assert "Pixel Tag" in BRANDS["Google"]["products"]
assert "Ultra 4" in BRANDS["Apple"]["products"]["Apple Watch"]["models"]
assert "Series 12" in BRANDS["Apple"]["products"]["Apple Watch"]["models"]
assert "5 Wireless" in BRANDS["Apple"]["products"]["AirPods"]["models"]

duo, reason = _canonicalize_name("Apple iPhone Duo 256GB Star White", "Apple")
assert reason is None, reason
assert duo == "iPhone Duo 256GB Star White eSIM", duo
assert get_iphone_sim_type("iPhone Duo", "CN") == "eSIM"
assert _appledb_known("iPhone Duo")
assert _quality_verdict("Apple", "Телефоны", duo, 250000)[0] == "suspicious"

airpods, reason = _canonicalize_name("AirPods 5 Wireless", "Apple")
assert reason is None, reason
assert airpods == "AirPods 5 Wireless", airpods
assert _appledb_known("AirPods 5 Wireless")

watch, reason = _canonicalize_name("Apple Watch Ultra 4 49mm Black Titanium", "Apple")
assert reason is None, reason
assert watch.startswith("Watch Ultra 4 49mm"), watch
watch12, reason = _canonicalize_name("Apple Watch Series 12 42mm Light Gold", "Apple")
assert reason is None, reason
assert watch12.startswith("Watch Series 12 42mm"), watch12

items = parse_pricelist(
    "Google Pixel 11 Pro Fold 256GB Obsidian - 120.000\n"
    "Pixel 11 12/256 Obsidian - 65.000\n"
    "AirPods 5 Wireless - 35.000\n"
    "Apple Watch Ultra 4 49mm Black Titanium - 110.000\n"
    "iPhone Duo 256GB Night Sky - 250.000"
)
assert len(items) == 5, items
assert [x["price"] for x in items] == [120000, 65000, 35000, 110000, 250000], items
assert items[0]["brand"] == "Google" and items[0]["category"] == "Телефоны", items[0]
assert items[2]["product"].lower().startswith("airpods 5"), items[2]
assert items[4]["brand"] == "Apple", items[4]

print("2026 device regression tests: OK")
for item in items:
    print(item)
