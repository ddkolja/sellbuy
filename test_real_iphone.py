"""Тест с реальными данными iPhone Air + iPhone 17 Pro от поставщика."""
from parser_engine import parse_pricelist

MSG_IPHONE_AIR = """
iPhone Air

01/04/2026 🆕

Гарантия 14 дней со дня покупки  🛍 
Получите дополнительную гарантию от 📱📱📱:

 🛡+1 месяц -1.000 НОВИНКА
 🛡+3 месяца -3.000
 🛡+6 месяцев -6.000
 🛡+12 месяцев -10.000

🔌20w -1.800🇪🇺

Dual USB -C Port 35W -7.000
Зарядка Apple MagSafe (1м) 25w-5.500
Зарядка Apple MagSafe (2м) 25w-6.500

🎧AirPods 4 (2024)-10.000
🎧AirPods 4 (2024) с шумоподавлением -13.000

🎧AirPods pro 2 USB-C кейс (2023) MagSafe -15.000🇮🇳

🎧AirPods pro 3 🆕-18.800🇰🇼

Apple Battery для iPhone Air -10.500

Чехлы Pitaka click*

Air 256 Blue-73.500🇺🇸🇯🇵eSim 
Air 256 Blue-72.300🇺🇸eSim актив 🔥
Air 256 Gold-73.500🇺🇸🇯🇵eSim
Air 256 White-73.500🇺🇸🇯🇵eSim 
Air 256 Black-79.500🇺🇸🇯🇵eSim
Air 256 Black-75.500🇺🇸eSimактив 🔥

Air 512 Bluе -89.000🇯🇵eSim
Air 512 Gold-97.000🇯🇵ESim 
Air 512 White-🚗🇯🇵eSim
Air 512 Black-101.500🇯🇵eSim
Air 512 Black-99.000🇺🇸eSim актив 🔥

Air 1TB Blue-106.000🇪🇺🇯🇵eSim 
Air 1TB Gold-110.000🇪🇺🇯🇵eSim
Air 1TB White-110.000🇪🇺🇯🇵eSim
Air 1TB Black-🚘🇯🇵eSim

🚘- в пути ,ожидаем поступления!
"""

MSG_17PRO = """
iPhone 17 Pro

01/04/2026🆕

Гарантия 14 дней со дня покупки  🛍 

🎧AirPods 4 (2024)-10.000
🎧AirPods 4 (2024) с шумоподавлением -13.000

            17 Pro 256/512/1TB

17 Pro 256 Silver-107.500🇭🇰🇰🇷(1sim+e sim)
17 Pro 256 Silver -98.000🇯🇵е sim 
17 Pro 256 Silver -96.500🇺🇸е sim актив 🔥
17 Pro 256 Orange-106.000🇰🇷🇭🇰(1sim+e sim)
17 Pro 256 Orange-97.000🇯🇵е sim 
17 Pro 256 Blue-106.700🇰🇷🇭🇰🇪🇺(1sim+e sim)
17 Pro 256 Blue-97.000🇯🇵е sim 

17 Pro 512 Silver-123.900🇰🇷🇭🇰(1sim+e sim)
17 Pro 512 Orange-124.000🇰🇷🇭🇰(1sim+e sim)
17 Pro 512 Blue-125.000🇰🇷🇭🇰(1sim+e sim)

       17 Pro Max 256/512/1TB/2TB

17 Pro Max 256 Silver-113.000🇰🇷🇭🇰(1sim+e sim)
17 Pro Max 256 Orange-113.400🇰🇷🇭🇰(1sim+e sim)
17 Pro Max 512 Silver-131.300🇰🇷🇭🇰(1sim+e sim)
17 Pro Max 1TB Blue-153.000🇰🇷🇭🇰(1sim+e sim)
17 Pro Max 2TB Silver-179.500🇰🇷🇭🇰(1sim+e sim)🚘
"""

for label, msg in [("iPhone Air", MSG_IPHONE_AIR), ("iPhone 17 Pro", MSG_17PRO)]:
    items = parse_pricelist(msg)
    print(f"\n=== {label}: {len(items)} позиций ===")
    for it in items:
        flags = it.get('flags', '')
        flag_display = f" [{flags}]" if flags else ""
        print(f"  [{it['category']}] {it['product']} -> {it['price']}{flag_display}")
