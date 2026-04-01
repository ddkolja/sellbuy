
import sys
import os
import re

# Подгружаем окружение, чтобы видеть dictionaries.py и прочее
sys.path.append(os.getcwd())

from dictionaries import BRANDS

def test_parse_logic(text):
    print(f"--- АНАЛИЗ СООБЩЕНИЯ (всего {len(text.splitlines())} строк) ---")
    
    current_category = None
    current_product = None
    current_model_context = None
    
    items = []
    
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if not line or len(line) < 3:
            continue
            
        # 1. Пропуски мусора (номера телефонов, условия гарантии)
        if re.search(r'\+7\s?9\d\d|8\s?9\d\d', line): continue
        if "гарантия" in line.lower() or "гарантию" in line.lower(): continue
        if "От" in line and "-" in line and len(line) < 20: continue # Оптовые цены
        
        # 2. Определение заголовка (обычно без цены)
        # Игнорируем года 2023-2027 как цены
        price_match = re.search(r'(\d{1,3}[\s.]?\d{3})(?:\s*₽)?', line)
        if price_match:
            p_val = int(price_match.group(1).replace(".", "").replace(" ", ""))
            if 2023 <= p_val <= 2027: # Это год, а не цена
                price_match = None
        
        if not price_match:
            # Пытаемся понять, что за заголовок
            line_lower = line.lower()
            if "airpods" in line_lower: 
                current_product = "AirPods"
                current_category = "Наушники"
                current_model_context = None
            elif "pencil" in line_lower:
                current_product = "Pencil"
                current_category = "Аксессуары"
                current_model_context = None
            elif "watch" in line_lower:
                current_product = "Watch"
                current_category = "Часы"
                current_model_context = None
            elif "блоки" in line_lower or "power adapter" in line_lower:
                current_product = "Power Adapter"
                current_category = "Аксессуары"
                current_model_context = None
            elif "magbot" in line_lower or "magsafe" in line_lower:
                current_product = "MagSafe"
                current_category = "Аксессуары"
                current_model_context = None
            
            # Уточняем под-модель в заголовке
            if "max" in line_lower: current_model_context = "Max"
            if "pro" in line_lower: current_model_context = "Pro"
            if "2024" in line_lower: current_model_context = (current_model_context or "") + " 2024"
            
            continue

        # 3. Обработка строки с ценой
        price = int(price_match.group(1).replace(".", "").replace(" ", ""))
        name_part = line[:price_match.start()].strip().strip('-–—:=→').strip()
        
        # Убираем повторы AirPods AirPods
        if current_product and current_product.lower() in name_part.lower():
            display_product = ""
        else:
            display_product = current_product or ""
            
        full_name = []
        if display_product: full_name.append(display_product)
        if current_model_context and current_model_context.lower() not in name_part.lower(): 
            full_name.append(current_model_context)
        
        full_name.append(name_part)
        
        sku_match = re.search(r'\b([A-Z][A-Z0-9]{3,8})\b', name_part)
        sku = sku_match.group(1) if sku_match else ""
        
        items.append({
            "sku": sku,
            "name": " ".join(full_name).replace("  ", " ").strip().replace("ðŸŽ§", "").replace("ðŸ“¸", "").replace("ðŸ†•", "").strip(),
            "price": price,
            "category": current_category
        })

    # Вывод результата для проверки пользователем
    print(f"{'SKU':<10} | {'Название товара':<45} | {'Цена':<10} | {'Категория'}")
    print("-" * 85)
    for it in items:
        print(f"{it['sku']:<10} | {it['name']:<45} | {it['price']:<10} | {it['category']}")
    print(f"\nИТОГО: {len(items)} позиций.")

if __name__ == "__main__":
    with open("/root/sellbuybot/debug_raw_msg.txt", "r", encoding="utf-8") as f:
        test_parse_logic(f.read())
