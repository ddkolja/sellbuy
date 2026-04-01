def _find_price(text: str) -> int | None:
    """Ищет цену в тексте. Обрабатывает все форматы."""
    import re
    prices = []
    text_lower = text.lower()

    def add_price(p: int):
        # Года 2020-2030 никогда не считаются ценой.
        if 2020 <= p <= 2030:
            return
        if 500 <= p <= 9999999: # Минимум 500 для электроники (чехлы могут быть дешевле, но тут ловим основное)
            prices.append(p)

    # 1. Формат с явной валютой — приоритет (55200₽, 55 200 руб, $500)
    # "55200₽", "55 200 руб"
    for m in re.finditer(r'(\d{1,4}[\s\.]?\d{3}|(?:\b\d{3,7}\b))\s*(?:₽|руб|р\.?|rub)', text_lower):
        try:
            add_price(int(re.sub(r'[\s\.]', '', m.group(1))))
        except (ValueError, TypeError): pass

    # "$500"
    for m in re.finditer(r'\$\s*(\d{1,3}[\s\.]?\d{3}|\d{2,6})', text_lower):
        try:
            price_val = int(re.sub(r'[\s\.]', '', m.group(1)))
            if price_val < 500: price_val *= 1000 # "78$" -> 78000
            add_price(price_val)
        except (ValueError, TypeError): pass

    # 2. Форматы с разделителями (->, :, - )
    # "-> 55 200" или "→ 55200"
    for m in re.finditer(r'[-–—=]>\s*(\d{1,3}[\s\.]?\d{3})', text_lower):
        try:
            add_price(int(re.sub(r'[\s\.]', '', m.group(1))))
        except (ValueError, TypeError): pass

    # ": 78.000" или ": 50000"
    for m in re.finditer(r':\s*(\d{1,3}[\.\s]?\d{3})', text_lower):
        try:
            add_price(int(re.sub(r'[\s\.]', '', m.group(1))))
        except (ValueError, TypeError): pass

    # "- 11500" (дефис + пробел + число)
    for m in re.finditer(r'(?:^|[\s])[-–—]\s+(\d{2,3}[\s\.]?\d{3})\b', text_lower):
        try:
            add_price(int(re.sub(r'[\s\.]', '', m.group(1))))
        except (ValueError, TypeError): pass

    # 3. Короткая запись "55к", "55 k"
    for m in re.finditer(r'(\d{2,3})\s*(?:к|k|тыс)', text_lower):
        try:
            add_price(int(m.group(1)) * 1000)
        except (ValueError, TypeError): pass

    # 4. Число в конце строки (самый низкий приоритет)
    # Ищем только если ничего не нашли сверху, чтобы не ловить "iPhone 16 128"
    if not prices:
        for line in text.split('\n'):
            line = line.strip()
            # Ищем 5-6 цифр или 2-3 цифры с пробелом/точкой ("78 000", "115.500")
            m = re.search(r'\b(\d{2,3}[\s\.]\d{3}|\d{4,6})\s*$', line)
            if m:
                try:
                    price_val = int(re.sub(r'[\s\.]', '', m.group(1)))
                    add_price(price_val)
                except (ValueError, TypeError): pass

    if prices:
        # ПРИОРИТЕТ МАКСИМАЛЬНОЙ ЦЕНЫ: если в строке есть 1300 и 42000, 
        # 1300 это мусор, 42000 это цена.
        return max(prices)
    
    return None

import sys
text = sys.stdin.read()
res = _find_price(text)
if res:
    print(res)
else:
    print("None")
