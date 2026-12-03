import csv
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "server_patch" / "iphone18_today.json"
OUTPUT = ROOT / "tilda_iphone18_import.csv"

HEADERS = [
    "Brand", "SKU", "Category", "Title", "Description", "Text", "Photo",
    "Price", "Quantity", "Price Old", "Editions", "Modifications",
    "External ID", "Parent UID", "VAT", "FFD1", "FFD2",
]

MODELS = {
    "iPhone 18 Pro": {
        "parent": "VB-IP18PRO",
        "photo": "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-finish-select-black-202609?wid=940&hei=1112&fmt=png-alpha",
        "description": (
            "Флагман Apple 2026 года с экраном Super Retina XDR 6,3″, "
            "ProMotion до 120 Гц, чипом A20 Pro и камерой 48 Мп. "
            "Выберите память, цвет и версию SIM."
        ),
        "text": (
            "Память: 256 ГБ, 512 ГБ, 1 ТБ или 2 ТБ. Цвета: чёрный, бургунди, "
            "ледниковый голубой и серебристый. Экран OLED 6,3″ 2622×1206 с ProMotion "
            "до 120 Гц. Чип A20 Pro. Основная камера 48 Мп с переменной диафрагмой, "
            "фронтальная камера 18 Мп Center Stage. Защита IP68, Ceramic Shield 2, "
            "USB‑C с USB 3, MagSafe и Qi2 до 25 Вт. До 36 часов воспроизведения видео. "
            "Вариант eSIM работает без физической SIM‑карты; вариант nano‑SIM + eSIM "
            "имеет физический слот и eSIM. "
            "Оригинальный смартфон Apple. Наличие и гарантийные условия подтверждаем до оплаты."
        ),
    },
    "iPhone 18 Pro Max": {
        "parent": "VB-IP18PROMAX",
        "photo": "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-max-finish-select-black-202609?wid=940&hei=1112&fmt=png-alpha",
        "description": (
            "Флагман Apple 2026 года с большим экраном Super Retina XDR 6,9″, "
            "ProMotion до 120 Гц, чипом A20 Pro и камерой 48 Мп. "
            "Выберите память, цвет и версию SIM."
        ),
        "text": (
            "Память: 256 ГБ, 512 ГБ, 1 ТБ или 2 ТБ. Цвета: чёрный, бургунди, "
            "ледниковый голубой и серебристый. Экран OLED 6,9″ 2868×1320 с ProMotion "
            "до 120 Гц. Чип A20 Pro. Основная камера 48 Мп с переменной диафрагмой, "
            "фронтальная камера 18 Мп Center Stage. Защита IP68, Ceramic Shield 2, "
            "USB‑C с USB 3, MagSafe и Qi2 до 25 Вт. До 45 часов воспроизведения видео. "
            "Вариант eSIM работает без физической SIM‑карты; вариант nano‑SIM + eSIM "
            "имеет физический слот и eSIM. "
            "Оригинальный смартфон Apple. Наличие и гарантийные условия подтверждаем до оплаты."
        ),
    },
}

COLOR_DISPLAY = {
    "Black": "Чёрный",
    "Burgundy": "Бургунди",
    "Glacier": "Ледниковый голубой",
    "Silver": "Серебристый",
}
COLOR_CODE = {"Black": "BLK", "Burgundy": "BURG", "Glacier": "GLAC", "Silver": "SILV"}
PHOTO_URLS = {
    ("iPhone 18 Pro", "Black"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-finish-select-black-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro", "Burgundy"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-finish-select-burgundy-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro", "Glacier"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-finish-select-glacier-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro", "Silver"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-finish-select-silver-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro Max", "Black"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-max-finish-select-black-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro Max", "Burgundy"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-max-finish-select-burgundy-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro Max", "Glacier"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-max-finish-select-glacier-202609?wid=940&hei=1112&fmt=png-alpha",
    ("iPhone 18 Pro Max", "Silver"): "https://store.storeimages.cdn-apple.com/1/as-images.apple.com/is/iphone-18-pro-max-finish-select-silver-202609?wid=940&hei=1112&fmt=png-alpha",
}
PATTERN = re.compile(
    r"^(iPhone 18 Pro Max|iPhone 18 Pro) (256GB|512GB|1TB|2TB) "
    r"(Black|Silver|Glacier|Burgundy) (eSIM|SIM)$"
)


def site_price(buy: int) -> int:
    # 6000 ₽ целевой прибыли + 6% налог + 1% комиссия банка.
    return math.ceil(((buy + 6000) / 0.93) / 100) * 100


def load_variants():
    # Generic rows without color/SIM are deliberately excluded. For duplicate
    # configurations we keep the lowest fresh supplier price.
    best = {}
    for row in json.loads(SOURCE.read_text(encoding="utf-8")):
        match = PATTERN.match(row["full_name"])
        if not match or not row.get("flags"):
            continue
        model, storage, color, sim = match.groups()
        key = (model, storage, color, sim)
        item = {
            "model": model,
            "storage": storage,
            "color": color,
            "sim": sim,
            "region": row["flags"],
            "buy": int(row["supplier_price"]),
        }
        if key not in best or item["buy"] < best[key]["buy"]:
            best[key] = item
    return sorted(
        best.values(),
        key=lambda x: (
            list(MODELS).index(x["model"]),
            {"256GB": 0, "512GB": 1, "1TB": 2, "2TB": 3}[x["storage"]],
            x["color"],
            0 if x["sim"] == "eSIM" else 1,
        ),
    )


def variant_values(item):
    parent = MODELS[item["model"]]["parent"]
    sim_code = "ESIM" if item["sim"] == "eSIM" else "NSIM"
    sim_display = "eSIM" if item["sim"] == "eSIM" else "nano‑SIM + eSIM"
    sku = f"{parent}-{item['storage']}-{COLOR_CODE[item['color']]}-{sim_code}"
    title = (
        f"{item['model']} {item['storage']} {COLOR_DISPLAY[item['color']]} "
        f"{sim_display}"
    )
    editions = (
        f"Память:{item['storage']};Цвет:{COLOR_DISPLAY[item['color']]};"
        f"SIM:{sim_display}"
    )
    return sku, title, editions


variants = load_variants()

with OUTPUT.open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=HEADERS, delimiter=";", quoting=csv.QUOTE_ALL)
    writer.writeheader()
    for model, config in MODELS.items():
        parent = config["parent"]
        writer.writerow({
            "Brand": "Apple",
            "Category": "Смартфоны Apple",
            "Title": model,
            "Description": config["description"],
            "Text": config["text"],
            "Photo": config["photo"],
            "External ID": parent,
            "VAT": "0",
            "FFD1": "commodity",
            "FFD2": "full_payment",
        })
        model_variants = [item for item in variants if item["model"] == model]
        for index, item in enumerate(model_variants):
            sku, title, editions = variant_values(item)
            # Turn the already-imported placeholder into a real variant.
            # Keep the previously imported external ID so Tilda updates the
            # existing variant instead of creating a duplicate. The public SKU
            # deliberately omits the supplier region.
            external_id = (
                f"{parent}-256GB--" if index == 0
                else f"{parent}-{item['storage']}-{COLOR_CODE[item['color']]}-"
                f"{'ESIM' if item['sim'] == 'eSIM' else 'NSIM'}-{item['region']}"
            )
            writer.writerow({
                "Brand": "Apple",
                "SKU": sku,
                "Category": "Смартфоны Apple",
                "Title": title,
                "Photo": PHOTO_URLS[(item["model"], item["color"])],
                "Price": site_price(item["buy"]),
                "Quantity": 1,
                "Editions": editions,
                "External ID": external_id,
                "Parent UID": parent,
            })

print({
    "parents": len(MODELS),
    "variants": len(variants),
    "by_model": {model: sum(v["model"] == model for v in variants) for model in MODELS},
    "output": str(OUTPUT),
})
