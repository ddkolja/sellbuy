
import sys
import os

# Добавляем путь к проекту
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from parser_engine import parse_pricelist

test_text = """
AirPods

31/03/2026

14-дневная гарантия с даты покупки 🛒

Получите дополнительную гарантию от 📱📱📱! 

 🛡 +1 месяц -1.000 НОВИНКА
 🛡 +3 месяца -3.000
 🛡 +6 месяцев -4.000
 🛡 +12 месяцев -4.500

Pitaka AirPods click*

                     AirPods

🎧EarPods с разъёмом USB-C -3.000🇪🇺
🎧EarPods с разъёмом Lighting -2.500🇪🇺

🎧AirPods 4 (2024)-10.000

🎧AirPods 4 (2024) с шумуоподавлением -13.000

🎧AirPods pro 2 USB-C кейс (2023) MagSafe -15.000🇮🇳

🎧AirPods pro 3 🆕-18.800🇰🇼
🎧AirPods pro 3 -17.000(уценка/потертости на боксе)

            🆕AirPods Max 2024🆕

🎧AirPods Max Midnight-43.500
🎧AirPods Max Starlight-45.500
🎧AirPods Max Blue -43.500
🎧AirPods Max Purple -44.500
🎧AirPods Max Orange -47.000

🎧AirPods Max Blue Lightning -39.000


          Оригинальные блоки💻

🔌20 w -1800🇪🇺

От 10 -1.600
От 20 -1.500
От 50- 1400
От 70 -1300
От 100-1.100
От 250 -1.050

Apple Power Adapter 35W Dual USB-C Port MW2K3 -7.000🇷🇺
Apple Power Adapter 35W Dual USB-C Port MNWM3 - 4.500🇺🇸
Apple Power Adapter 96W USB-C MX0J2 -7.000🇺🇸
Apple Power Adapter 140W USB-C MLYU3 -8.500🇺🇸

📸MagSafe Battery Case iPhone Air - 9.700
📸Apple MagSafe Duo MHXF3 -10.500

Apple Мультипорт USB-C to Digital MUF82 -6.000
 
            Зарядка Apple

📸MagSafe Charger 1m 2025г MGD74-5.800
📸MagSafe Charger 2m 2025г MGDM4-6.000

Кабель Apple (плетёный) USB-C / USB-C, 1м, 60W белый - 2.000
Кабель Apple (плетёный) USB-C / USB-C, 2м, 160W белый - 2.500

Apple кабель USB-C to MagSafe 3 Silver 2m MLYV3 - 5.500
Apple кабель USB-C to MagSafe 3 Midnight 2m MPL43 - 5.500
Apple кабель USB-C to MagSafe 3 Space Gray 2m MPL23 - 5.500

Apple Watch Magnetic Charger USB C -4.000

                Pencil

Pencil ✏️ -8.500 USB-C 
Apple Pencil 2 -7.900
Apple Pencil Pro -9.500

📸🔘AirTag -3.700
📸🔘AirTag (2026) -4.200
📸🔘AirTag 4 pack -8.500
📸🔘AirTag (2026) 4 pack-12.000

📸Magic Mouse Black USB-C -9.500
📸Magic Mouse White USB-C -8.500

📸Apple TV 4K 128 2022 -16.500
📸Apple TV 4K 64 2022 -14.700
Apple TV  Siri Remote MW5G3 -7.500

📸Magic Trackpad White MXK93-13.500🇺🇸
📸Magic Trackpad Black MXKA3 -13.200🇺🇸

📸Magic Keyboard Touch ID USB-C White MXCK3 - 16.500🇺🇸

📸Magic Keyboard Touch ID Numeric USB-C Black MXK83 - 18.800🇺🇸
📸Magic Keyboard Touch ID Numeric USB-C White MXK73 - 17.800🇺🇸


MacBook Pro 16 Leather Sleeve -20.000
⌨️Magic Keyboard Touch ID 
Numeric White USB-C🇺🇸(MXK73) — 16.500
📸⌨️ Magic TrackPad Silver (MK2D3) — 11.500
              
    🎧AirPods по отдельности!

🎧AirPods 2 Box -2.600

🎧AirPods 4 Box -3.300
🎧AirPods 4 Левое ухо -4.500
🎧AirPods 4 Правое ухо -5.000

🎧AirPods 4 ANC
Box -5.400
🎧AirPods 4 ANC
Левое ухо -6.200
🎧AirPods 4 ANC
Правое ухо -6.200

🎧AirPods Pro USB-C Box -6.000
🎧AirPods Pro USB-C Левое ухо - 7.500
🎧AirPods Pro USB-C Правое ухо -6.800

🎧AirPods Pro 3 USB-C Box -7.500
🎧AirPods Pro 3 USB-C Левое ухо - 9.000
🎧AirPods Pro 3 USB-C Правое ухо -9.000
"""

items = parse_pricelist(test_text)
print(f"--- РЕЗУЛЬТАТ (Собрано: {len(items)}) ---")
for it in items:
    # Имитируем генерацию имени как в parser_module
    product = it.get('product') or ''
    model = it.get('model') or ''
    name = f"{product} {model}".strip()
    print(f"[{it['category']}] {name} -> {it['price']} RUB")
