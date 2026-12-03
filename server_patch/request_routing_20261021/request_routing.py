"""Shared price-request recipients and catalog matching for the customer bot."""
import json
import os
from pathlib import Path

CONFIG_PATH = Path("/root/pricebot/request_routing.json")
CATALOG_PATH = Path("/root/pricebot/launch_catalog.json")
DEFAULT_RECIPIENTS = [
    {"user_id": 297946910, "label": "Администратор", "enabled": True, "scope": "all", "categories": [], "products": []},
    {"user_id": 5740007734, "label": "@veranda_by39", "enabled": True, "scope": "all", "categories": [], "products": []},
]


def catalog_positions():
    try:
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        return [row for row in data.get("positions", []) if isinstance(row, list) and len(row) == 3]
    except (OSError, ValueError):
        return []


def default_config():
    return {"recipients": [dict(r) for r in DEFAULT_RECIPIENTS]}


def normalize_config(data):
    if not isinstance(data, dict) or not isinstance(data.get("recipients"), list):
        raise ValueError("Нужен список получателей")
    if len(data["recipients"]) > 30:
        raise ValueError("Не более 30 получателей")
    positions = catalog_positions()
    categories = {row[0] for row in positions}
    products = {" | ".join(row) for row in positions}
    normalized, seen = [], set()
    for raw in data["recipients"]:
        if not isinstance(raw, dict):
            raise ValueError("Неверный получатель")
        uid = int(raw.get("user_id", 0))
        if uid <= 0 or uid in seen:
            raise ValueError("ID Telegram должен быть положительным и уникальным")
        seen.add(uid)
        scope = raw.get("scope", "all")
        if scope not in ("all", "categories", "products"):
            raise ValueError("Неизвестный охват")
        selected_categories = raw.get("categories", [])
        selected_products = raw.get("products", [])
        if not isinstance(selected_categories, list) or not isinstance(selected_products, list):
            raise ValueError("Неверный список категорий или товаров")
        if any(x not in categories for x in selected_categories) or any(x not in products for x in selected_products):
            raise ValueError("Категория или товар отсутствует в каталоге")
        if raw.get("enabled", True) and scope == "categories" and not selected_categories:
            raise ValueError("Выберите хотя бы одну категорию")
        if raw.get("enabled", True) and scope == "products" and not selected_products:
            raise ValueError("Выберите хотя бы один товар")
        normalized.append({
            "user_id": uid, "label": str(raw.get("label", ""))[:80].strip() or str(uid),
            "enabled": bool(raw.get("enabled", True)), "scope": scope,
            "categories": sorted(set(selected_categories)),
            "products": sorted(set(selected_products)),
        })
    if not any(r["enabled"] for r in normalized):
        raise ValueError("Включите хотя бы одного получателя")
    return {"recipients": normalized}


def load_config():
    if not CONFIG_PATH.exists():
        return default_config()
    return normalize_config(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))


def save_config(data):
    clean = normalize_config(data)
    temp = CONFIG_PATH.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(clean, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, CONFIG_PATH)
    return clean


def recipients_for(category, brand, position, config=None):
    config = config or load_config()
    key = " | ".join((category, brand, position))
    recipients = []
    for row in config["recipients"]:
        if not row["enabled"]:
            continue
        if row["scope"] == "all" or (row["scope"] == "categories" and category in row["categories"]) or (row["scope"] == "products" and key in row["products"]):
            recipients.append(row["user_id"])
    return recipients


def can_reply(uid):
    return uid == 297946910 or any(r["user_id"] == uid and r["enabled"] for r in load_config()["recipients"])
