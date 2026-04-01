import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parser_engine
from parser_engine import _find_brand_product_model, BRANDS

print("Pro Digital Edition aliases:", BRANDS["Sony"]["products"]["PlayStation 5"]["models"]["Pro Digital Edition"])
print("Slim Digital Edition aliases:", BRANDS["Sony"]["products"]["PlayStation 5"]["models"]["Slim Digital Edition"])
print("Slim Disc Edition aliases:", BRANDS["Sony"]["products"]["PlayStation 5"]["models"]["Slim Disc Edition"])

line = "🎮sony playstation pro digital edition (7000b) - 80000🇯🇵".lower()

# Mocking the context loop
found_model = None
prod_data = BRANDS["Sony"]["products"]["PlayStation 5"]
sorted_models = sorted(
    prod_data.get("models", {}).items(),
    key=lambda x: max(len(a) for a in x[1]),
    reverse=True
)
for mn, ma in sorted_models:
    print(f"Checking {mn} (maxlen {max(len(a) for a in ma)}): {ma}")

for model_name, model_aliases in sorted_models:
    for alias in model_aliases:
        import re
        if re.search(r'\b' + re.escape(alias) + r'\b', line):
            found_model = model_name
            print("MATCHED ALIAS:", alias)
            break
    if found_model:
        break

print("FOUND MODEL:", found_model)
