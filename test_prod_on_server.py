import sys
import os
# Добавляем текущую директорию в путь, чтобы импорт работал
sys.path.append(os.getcwd())

import parser_engine

def test_on_server():
    try:
        with open("/root/sellbuybot/debug_raw_msg.txt", "r", encoding="utf-8") as f:
            text = f.read()
        
        print(f"--- ТЕСТ РЕАЛЬНОГО ДВИЖКА (длина текста: {len(text)}) ---")
        items = parser_engine.parse_pricelist(text)
        
        print(f"Найдено позиций: {len(items)}")
        for i, it in enumerate(items[:10]):
            print(f"{i+1}. {it.get('full_name')} | {it.get('price')} | {it.get('sku_raw')}")
            
    except Exception as e:
        print(f"ОШИБКА ПРИ ТЕСТЕ: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_on_server()
