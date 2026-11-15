# ===== СЛОВАРИ ТОВАРОВ ДЛЯ ПАРСИНГА =====
import re


WTB_MARKERS = [
    "куплю", "купим", "ищу", "ищем", "нужен", "нужна", "нужны",
    "предложите", "wtb", "want to buy", "кто продаст",
    "есть у кого", "возьму", "хочу купить", "скупка",
    "кто может предложить", "нужно найти", "в поиске",
    "кто продаёт", "кто продает", "кто может достать",
    "ищу для клиента", "нужна закупка", "закуплю",
    "артикул товара", "это артикул",
    "запрос на товар",
]

WTS_MARKERS = [
    "продам", "продаю", "продаём", "прайс", "price", "в наличии", "wts",
    "отдам", "цены", "оптом", "сток", "распродажа",
    "новые запечатанные", "sealed", "запечатан",
    "есть в наличии", "предлагаю", "готов отдать",
    "want to sell", "отдам за", "актуальный прайс",
    "актуальные цены", "наш прайс", "актуальный price",
    "прайс в шапке", "price в шапке",
    "наш магазин", "для заказа", "ссылка на канал",
    "только новая оригинальная", "оригинальная техника",
    "b2b-прайс", "b2b прайс",
]

SERVICE_MARKERS = [
    "ремонт", "прошивка", "прошью", "разблокировка", "разблокирую",
    "разлочка", "jailbreak", "джейлбрейк", "unlock", "анлок",
    "замена экрана", "замена стекла", "замена батареи", "замена аккумулятора",
    "восстановление", "пайка", "диагностика", "чистка",
    "icloud", "айклауд", "mdm", "мдм", "frp",
    "перепрошивка", "даунгрейд", "обновление по",
]

SPAM_MARKERS = [
    "дропшиппинг", "dropshipping", "подработк", "заработ", "вакансия",
    "партнёр", "партнер", "без вложений", "пассивный доход",
    "работа на дому", "удалённая работа", "удаленная работа",
    "схема заработка", "дополнительный доход",
    "инвестиц", "казино", "ставки",
    "букмекер", "ставка дня", "бесплатные прогноз",
    "нарко", "наркошоп", "закладк",
    "ищу человека", "можно встретиться", "познакомлюсь",
    "ищу девушку", "ищу парня", "интим", "эскорт",
    "хочу познакомиться", "давай встретимся",
    "возьму на работу", "требуются сотрудники",
    "нужен человек", "нужны люди", "набираем",
    "помочь за приличную", "выплату", "после труда",
    "дополнительный заработок", "доход от",
    "поставщик для розничной", "прямой поставщик", "розничной сети",
    "торгуйте без своего склада",
    "курьер", "шабашк", "выгодную шабашк",
    "нужны водители", "нужны сотрудники", "нужен сотрудник",
    "разгрузка и выкладка", "выкладка товаров", "разнорабочие",
    "работа на личном авто", "работа в магазин", "набор в команду",
    "формат — удалённо", "формат — удаленно", "частичная занятость",
    "зп каждую неделю", "смены дневные", "смены ночные",
    "маркетплейс wb", "маркетплейс", "озон",
    "goodbuy", "не переплачивай",
    "забьём твою витрину", "коробками от техники",
    "выкуп техники", "дешевле рынка",
    "рассылка вашего сообщения",
]


# ===== БРЕНДЫ И ТОВАРЫ =====
BRANDS = {
    "Apple": {
        "aliases": ["apple", "эпл", "эппл", "яблоко", "iphone", "ipad", "ipro", "macbook", "airpods", "айфон", "айпад", "макбук",
                    "pencil pro", "pencil usb-c", "pencil usbc", "imac", "аймак", "mac mini", "mac studio", "mac pro"],
        "products": {
            "iPhone": {
                "aliases": ["iphone", "айфон", "ифон", "айф"],
                "category": "Телефоны",
                "models": {
                    "18 Pro Max": ["18 pro max", "18promax", "18пм", "18 про макс", "18pm", "18 промакс"],
                    "18 Pro": ["18 pro", "18pro", "18 про", "18p"],
                    "18 Plus": ["18 plus", "18 плюс", "18+"],
                    "18 Air": ["18 air", "18 эир"],
                    "18": ["iphone 18", "iphone18", "айфон 18"],
                    "17 Pro Max": ["17 pro max", "17пм", "17 про макс", "17pm", "17 промакс"],
                    "17 Pro": ["17 pro", "17 про", "17p"],
                    "17 Plus": ["17 plus", "17 плюс", "17+"],
                    "17 Air": ["17 air", "17 эир"],
                    "17": ["iphone 17", "айфон 17"],
                    "16 Pro Max": ["16 pro max", "16пм", "16 про макс", "16pm", "16 промакс"],
                    "16 Pro": ["16 pro", "16п", "16 про", "16p"],
                    "16 Plus": ["16 plus", "16 плюс", "16+"],
                    "16E": ["16e", "16е", "iphone 16e", "айфон 16e"],
                    "16": ["iphone 16", "айфон 16"],
                    "15 Pro Max": ["15 pro max", "15пм", "15 про макс", "15pm"],
                    "15 Pro": ["15 pro", "15п", "15 про", "15p"],
                    "15 Plus": ["15 plus", "15 плюс", "15+"],
                    "15": ["iphone 15", "айфон 15"],
                    "14 Pro Max": ["14 pro max", "14пм", "14 про макс"],
                    "14 Pro": ["14 pro", "14 про"],
                    "14 Plus": ["14 plus", "14 плюс", "14+"],
                    "14": ["iphone 14", "айфон 14"],
                    "13 Pro Max": ["13 pro max", "13пм", "13 про макс"],
                    "13 Pro": ["13 pro", "13 про"],
                    "13 Mini": ["13 mini", "13 мини"],
                    "13": ["iphone 13", "айфон 13"],
                    "SE": ["iphone se", "айфон se", "айфон се"],
                },
                # Финитные цвета Apple по каждой модели (для канона/валидации вариантов).
                # Старьё (iPhone 11/12 и ниже) не продаём — из моделей убрано.
                "colors": {
                    "18 Pro Max": ["Black", "Burgundy", "Glacier", "Blue", "Silver"],
                    "18 Pro": ["Black", "Burgundy", "Glacier", "Blue", "Silver"],
                    "18 Air": ["Black", "White", "Blue", "Gold"],
                    "18": ["Black", "White", "Blue", "Burgundy", "Glacier"],
                    "17 Pro Max": ["Cosmic Orange", "Deep Blue", "Silver"],
                    "17 Pro": ["Cosmic Orange", "Deep Blue", "Silver"],
                    "17 Air": ["Space Black", "Cloud White", "Light Gold", "Sky Blue"],
                    "17": ["Black", "White", "Sage", "Mist Blue", "Lavender"],
                    "16 Pro Max": ["Black Titanium", "Natural Titanium", "White Titanium", "Desert Titanium"],
                    "16 Pro": ["Black Titanium", "Natural Titanium", "White Titanium", "Desert Titanium"],
                    "16 Plus": ["Black", "White", "Pink", "Teal", "Ultramarine"],
                    "16E": ["Black", "White"],
                    "16": ["Black", "White", "Pink", "Teal", "Ultramarine"],
                    "15 Pro Max": ["Black Titanium", "White Titanium", "Natural Titanium", "Blue Titanium"],
                    "15 Pro": ["Black Titanium", "White Titanium", "Natural Titanium", "Blue Titanium"],
                    "15 Plus": ["Black", "Blue", "Green", "Yellow", "Pink"],
                    "15": ["Black", "Blue", "Green", "Yellow", "Pink"],
                    "14 Pro Max": ["Space Black", "Silver", "Gold", "Deep Purple"],
                    "14 Pro": ["Space Black", "Silver", "Gold", "Deep Purple"],
                    "14 Plus": ["Midnight", "Purple", "Starlight", "Blue", "Yellow", "Red"],
                    "14": ["Midnight", "Purple", "Starlight", "Blue", "Yellow", "Red"],
                    "13 Pro Max": ["Graphite", "Gold", "Silver", "Sierra Blue", "Alpine Green"],
                    "13 Pro": ["Graphite", "Gold", "Silver", "Sierra Blue", "Alpine Green"],
                    "13 Mini": ["Pink", "Blue", "Midnight", "Starlight", "Green", "Red"],
                    "13": ["Pink", "Blue", "Midnight", "Starlight", "Green", "Red"],
                    "SE": ["Midnight", "Starlight", "Red"],
                },
            },
            "iPad": {
                "aliases": ["ipad", "айпад", "айпэд", "ipro", "pad mini", "pad pro", "айпад мини", "айпад про"],
                "category": "Планшеты",
                "models": {
                    "Pro 13 M5": ["pro 13 m5", "про 13 м5", "ipro 13 m5", "ipad pro 13 m5"],
                    "Pro 11 M5": ["pro 11 m5", "про 11 м5", "ipro 11 m5", "ipad pro 11 m5", "ipro 11"],
                    "Pro 13 M4": ["pro 13 m4", "про 13 м4", "ipad pro 13"],
                    "Pro 11 M4": ["pro 11 m4", "про 11 м4", "ipad pro 11 m4", "ipad pro 11"],
                    "Air 13 M4": ["air 13 m4", "ipad air 13 m4", "air 13 (m4"],
                    "Air 11 M4": ["air 11 m4", "ipad air 11 m4", "air 11 (m4"],
                    "Air 13 M3": ["air 13 m3", "ipad air 13 m3", "air 13 (m3"],
                    "Air 11 M3": ["air 11 m3", "ipad air 11 m3", "air 11 (m3"],
                    "Air 13 M2": ["air 13 m2", "ipad air 13 m2", "air 13 (m2", "ipad air 13"],
                    "Air 11 M2": ["air 11 m2", "ipad air 11 m2", "air 11 (m2", "ipad air 11"],
                    "Mini 7": ["mini 7", "мини 7", "pad mini 7", "ipad mini 7", "mini 7 2024"],
                    "Mini 6": ["mini 6", "мини 6", "ipad mini 6"],
                    "11": ["ipad 11", "айпад 11", "ipad 11 2025", "11 поколение", "md4"],
                    "10": ["ipad 10", "айпад 10", "10 поколение"],
                }
            },
            "Apple Pencil": {
                "aliases": ["apple pencil", "pencil pro", "pencil usb-c", "pencil usbc", "эпл пенсил", "стилус apple", "pencil"],
                "category": "Аксессуары",
                "models": {
                    "Pro": ["pencil pro", "пенсил про"],
                    "USB-C": ["pencil usb-c", "pencil usbc", "pencil usb c"],
                    "2": ["pencil 2", "pencil (2", "пенсил 2", "pencil 2 поколение", "apple pencil 2"],
                    "1": ["pencil 1", "pencil (1", "пенсил 1", "pencil 1 поколение", "apple pencil 1"],
                }
            },
            "MacBook": {
                "aliases": ["macbook", "макбук", "мак бук"],
                "category": "Компьютеры",
                "models": {
                    "Pro 16 M5 Max": ["pro 16 m5 max", "про 16 м5 макс", "16 pro m5 max"],
                    "Pro 16 M5 Pro": ["pro 16 m5 pro", "про 16 м5 про", "16 pro m5 pro"],
                    "Pro 16 M5": ["pro 16 m5", "про 16 м5", "16 pro m5"],
                    "Pro 16 M4 Pro": ["pro 16 m4 pro", "про 16 м4 про", "16 pro m4 pro", "16 m4 pro"],
                    "Pro 16 M4 Max": ["pro 16 m4 max", "про 16 м4 макс", "16 pro m4 max", "16 m4 max"],
                    "Pro 16 M4": ["pro 16 m4", "про 16 м4", "16 pro m4", "16 m4"],
                    "Pro 16 M3 Pro": ["pro 16 m3 pro", "про 16 м3 про", "16 pro m3 pro"],
                    "Pro 16 M3 Max": ["pro 16 m3 max", "про 16 м3 макс", "16 pro m3 max"],
                    "Pro 16 M3": ["pro 16 m3", "про 16 м3", "pro 16", "16 pro m3"],
                    "Pro 16 M1": ["pro 16 m1", "про 16 м1", "16 pro m1"],
                    "Pro 14 M5 Pro": ["pro 14 m5 pro", "про 14 м5 про", "14 pro m5 pro"],
                    "Pro 14 M5 Max": ["pro 14 m5 max", "про 14 м5 макс", "14 pro m5 max"],
                    "Pro 14 M5": ["pro 14 m5", "про 14 м5", "14 pro m5"],
                    "Pro 14 M4 Pro": ["pro 14 m4 pro", "про 14 м4 про", "14 pro m4 pro", "14 m4 pro"],
                    "Pro 14 M4 Max": ["pro 14 m4 max", "про 14 м4 макс", "14 pro m4 max", "14 m4 max"],
                    "Pro 14 M4": ["pro 14 m4", "про 14 м4", "14 pro m4", "14 m4"],
                    "Pro 14 M3 Pro": ["pro 14 m3 pro", "про 14 м3 про", "14 pro m3 pro"],
                    "Pro 14 M3 Max": ["pro 14 m3 max", "про 14 м3 макс", "14 pro m3 max"],
                    "Pro 14 M3": ["pro 14 m3", "про 14 м3", "pro 14", "14 pro m3"],
                    "Pro 14 M1": ["pro 14 m1", "про 14 м1", "14 pro m1"],
                    "Air 15 M5": ["air 15 m5", "air 15 (m5", "macbook air 15 m5", "15 m5"],
                    "Air 13 M5": ["air 13 m5", "air 13 (m5", "macbook air 13 m5", "13 m5"],
                    "Air 15 M4": ["air 15 m4", "air 15 (m4", "macbook air 15 m4", "macbook air 15", "air 15", "эир 15 м4", "15 m4"],
                    "Air 15 M3": ["air 15 m3", "macbook air 15 m3", "air 15 (m3", "15 m3"],
                    "Air 15 M2": ["air 15 m2", "macbook air 15 m2", "air 15 (m2", "15 m2"],
                    "Air 13 M4": ["air 13 m4", "air 13 (m4", "macbook air 13 m4", "macbook air 13", "air 13", "эир 13 м4", "13 m4"],
                    "Air 13 M3": ["air 13 m3", "air 13 (m3", "macbook air 13 m3", "13 m3"],
                    "Air 13 M2": ["air 13 m2", "air 13 (m2", "macbook air 13 m2", "13 m2"],
                    "Air 13 M1": ["air 13 m1", "air 13 (m1", "macbook air 13 m1", "13 m1"],
                    "NEO": ["neo"],
                }
            },
            "EarPods": {
                "aliases": ["earpods", "ear pods", "еарподс"],
                "category": "Наушники",
                "models": {
                    "USB-C": ["usb-c", "usb c"],
                    "Lightning": ["lighting", "lightning"],
                }
            },
            "AirPods": {
                "aliases": ["airpods", "аирподс", "эирподс", "подсы", "аирподсы", "air pods", "air pods pro"],
                "category": "Наушники",
                "models": {
                    "5 Wireless": ["airpods 5 wireless", "air pods 5 wireless", "airpods 5 беспровод", "airpods 5 qi"],
                    "5": ["airpods 5", "air pods 5", "аирподс 5", "эирподс 5"],
                    "Pro 3": ["airpods pro 3", "air pods pro 3", "про 3"],
                    "Pro 2": ["airpods pro 2", "air pods pro 2", "про 2"],
                    "4 ANC": ["4 anc", "4 анц", "4 шумодав", "4 с шумодавом", "air pods 4 anc", "airpods 4 anc", "шумоподавлен", "шумуоподавлен"],
                    "4": ["airpods 4", "аирподс 4", "без шумодава", "air pods 4"],
                    "Max 2": ["max 2", "макс 2"],
                    "Max": ["airpods max", "аирподс макс"],
                }
            },
            "Apple Watch": {
                "aliases": ["apple watch", "эпл вотч", "часы apple", "iwatch", "watch ultra", "watch series", "watch se", "watch s"],
                "category": "Часы",
                "models": {
                    "Ultra 4": ["watch ultra 4", "ultra 4", "ультра 4", "awu4"],
                    "Ultra 3": ["watch ultra 3", "ultra 3", "ультра 3"],
                    "Ultra 2": ["watch ultra 2", "ultra 2", "ультра 2"],
                    "Ultra": ["watch ultra", "ультра"],
                    "Series 12": ["series 12", "watch 12", "aw12", "s12 ", " s12 ", "series12", "apple watch 12", "s12\t", "s12"],
                    "Series 11": ["series 11", "watch 11", "aw11", "s11 ", " s11 ", "series11", "apple watch 11", "s11\t", "s11"],
                    "Series 10": ["series 10", "watch 10", "s10 ", " s10 ", "series10", "s10\t", "s10"],
                    "Series 9": ["series 9", "watch 9", "s9 ", " s9 ", "series9", "s9\t", "s9"],
                    "Series 8": ["series 8", "watch 8", "s8 ", " s8 ", "series8", "s8\t", "s8"],
                    "Series 7": ["series 7", "watch 7", "s7 ", " s7 ", "series7", "s7\t", "s7"],
                    "SE 3": ["watch se 3", "watch se3", "se3", "watch se (3", "watch se 2025", "se 2025"],
                    "SE 2": ["watch se 2", "watch se2", "se 2", "se2", "watch se (2", "watch se 2024", "watch se 2023", "watch se 2022", "se 2024", "se 2023", "se 2022"],
                }
            },
            "Mac Mini": {
                "aliases": ["mac mini", "мак мини"],
                "category": "Компьютеры",
                "models": {
                    "M4 Pro": ["mac mini m4 pro", "m4 pro", "м4 про"],
                    "M4": ["mac mini m4", "m4", "м4", "мак мини м4"],
                    "M2 Pro": ["mac mini m2 pro", "m2 pro"],
                    "M2": ["mac mini m2", "m2"],
                    "M1": ["mac mini m1", "m1"],
                }
            },
            "Mac Studio": {
                "aliases": ["mac studio", "мак студио"],
                "category": "Компьютеры",
                "models": {
                    "M4 Ultra": ["mac studio m4 ultra", "m4 ultra"],
                    "M4 Max": ["mac studio m4 max", "m4 max"],
                    "M4": ["mac studio m4"],
                    "M2 Ultra": ["mac studio m2 ultra", "m2 ultra"],
                    "M2 Max": ["mac studio m2 max", "m2 max"],
                    "M2": ["mac studio m2"],
                }
            },
            "iMac": {
                "aliases": ["imac", "аймак"],
                "category": "Компьютеры",
                "models": {
                    "24 M4": ["imac 24 m4", "24 m4", "24 м4", "m4"],
                    "24 M3": ["imac 24 m3", "24 m3", "m3"],
                    "24 M1": ["imac 24 m1", "24 m1", "m1"],
                }
            },
            "Apple TV": {
                "aliases": ["apple tv", "эпл тв"],
                "category": "Умный дом",
                "models": {
                    "4K": ["apple tv 4k", "эпл тв 4к"],
                }
            },
            "HomePod": {
                "aliases": ["homepod", "хоумпод"],
                "category": "Умный дом",
                "models": {
                    "Mini": ["homepod mini", "хоумпод мини"],
                    "2": ["homepod 2"],
                }
            },
            "Studio Display": {
                "aliases": ["studio display", "apple display 27", "apple display series"],
                "category": "Мониторы",
                "models": {
                    "Nano-Texture Glass": ["nano glass", "nano-texture", "нанотекстур", "nano glass"],
                    "Standard Glass": ["standart glass", "standard glass", "стандарт", "standard"],
                }
            },
            "Pro Display XDR": {
                "aliases": ["pro display xdr", "pro display", "display xdr"],
                "category": "Мониторы",
                "models": {
                    "Nano-Texture Glass": ["nano glass", "nano-texture"],
                    "Standard Glass": ["standard glass", "стандарт"],
                }
            },
            "Pro Stand": {
                "aliases": ["pro stand", "apple pro stand", "apple stand"],
                "category": "Аксессуары",
                "models": {}
            },
            "VESA Mount": {
                "aliases": ["vesa mount", "apple vesa mount", "vesa adapter"],
                "category": "Аксессуары",
                "models": {}
            },
            "AirTag": {
                "aliases": ["airtag", "аиртаг", "эиртаг", "метка apple", "air tag"],
                "category": "Аксессуары",
                "models": {
                    "4 pack": ["4 pack", "4 штуки", "комплект 4"],
                    "1 pack": ["1 pack", "1 штука", "single"],
                }
            },
            "Magic Mouse": {
                "aliases": ["magic mouse", "мэджик маус", "мышь apple"],
                "category": "Аксессуары",
                "models": {
                    "Black": ["black", "черная"],
                    "White": ["white", "белая"],
                }
            },
            "Magic Trackpad": {
                "aliases": ["magic trackpad", "трекпад apple", "trackpad"],
                "category": "Аксессуары",
                "models": {
                    "Black": ["black", "черный"],
                    "White": ["white", "белый"],
                    "Silver": ["silver", "серебристый"],
                }
            },
            "Magic Keyboard": {
                "aliases": ["magic keyboard", "клавиатура apple", "keyboard apple"],
                "category": "Аксессуары",
                "models": {
                    "Touch ID Numeric": ["touch id numeric", "numeric", "с цифровым блоком"],
                    "Touch ID": ["touch id", "тач айди"],
                    "iPad Pro 13": ["ipad pro 13", "pro 13", "ipad 13 pro"],
                    "iPad Pro 11": ["ipad pro 11", "pro 11", "ipad 11 pro"],
                    "iPad Air 13": ["ipad air 13", "air 13", "ipad 13 air"],
                    "iPad Air 11": ["ipad air 11", "air 11", "ipad 11 air"],
                }
            },
            "Power Adapter": {
                "aliases": ["adapter", "power adapter", "адаптер", "зарядка", "блок питания", "20 w", "35w", "70w", "96w", "140w"],
                "category": "Аксессуары",
                "models": {
                    "140W": ["140w", "140 ватт"],
                    "96W": ["96w", "96 ватт"],
                    "70W": ["70w", "70 ватт"],
                    "35W": ["35w", "35 ватт"],
                    "20W": ["20 w", "20w", "20 ватт"],
                }
            },
            "MagSafe": {
                "aliases": ["magsafe", "магсейф", "magsafe charger", "magsafe duo", "magsafe battery"],
                "category": "Аксессуары",
                "models": {
                    "Battery Case": ["battery case", "чехол-аккумулятор"],
                    "Duo": ["magsafe duo"],
                    "Charger": ["magsafe charger"],
                }
            },
            "Cable": {
                "aliases": ["кабель", "cable"],
                "category": "Аксессуары",
                "models": {}
            },
            "Accessory": {
                "aliases": ["мультипорт", "multiport"],
                "category": "Аксессуары",
                "models": {}
            },
            "Siri Remote": {
                "aliases": ["siri remote"],
                "category": "Остальное",
                "models": {}
            },
        }
    },

    "OnePlus": {
        "aliases": ["oneplus", "один плюс", "1+", "onePlus"],
        "products": {
            "OnePlus": {
                "aliases": ["oneplus", "один плюс"],
                "category": "Телефоны",
                "models": {
                    "13": ["oneplus 13", "один плюс 13"],
                    "15": ["oneplus 15", "один плюс 15"],
                    "15R": ["oneplus 15r", "15r"],
                    "13R": ["oneplus 13r", "13r"],
                    "12R": ["oneplus 12r", "12r"],
                    "12": ["oneplus 12", "один плюс 12"],
                    "Nord 4": ["nord 4", "норд 4"],
                    "Nord CE 4": ["nord ce 4", "норд се 4"],
                }
            },
            "OnePlus Pad": {
                "aliases": ["oneplus pad", "один плюс пад"],
                "category": "Планшеты",
                "models": {
                    "2": ["pad 2", "пад 2"],
                }
            },
        }
    },

    "Samsung": {
        "aliases": ["samsung", "самсунг", "самс", "галакси", "galaxy"],
        "products": {
            "Power Adapter": {
                "aliases": ["блок samsung", "зарядка samsung", "power adapter", "адаптер samsung"],
                "category": "Аксессуары",
                "models": {
                    "45W": ["45w", "45 w", "45вт", "45 вт"],
                    "25W": ["25w", "25 w", "25вт", "25 вт"],
                }
            },
            "TV": {
                "aliases": ["samsung qe", "samsung ue", "qe85", "qe83", "qe77", "qe75", "qe65", "qe55", "qe50", "qe43", "qe32", "ue85", "ue55"],
                "category": "Телевизоры",
                "models": {}
            },
            "Soundbars": {
                "aliases": ["samsung hw-", "hw-b650f", "hw-b750f", "hw-q930f"],
                "category": "Саундбары",
                "models": {}
            },

            "Earphones": {
                "aliases": ["samsung earphones", "наушники samsung", "наушники type-c", "наушники akg"],
                "category": "Наушники",
                "models": {
                    "Type-C": ["type-c", "type c"],
                }
            },
            "Galaxy S": {
                "aliases": ["galaxy s", "галакси с", "галакси s", "samsung s", "s10", "s20", "s21", "s22", "s23", "s24", "s25", "s26"],
                "category": "Телефоны",
                "models": {
                    "S26 Ultra": ["s26 ultra", "с26 ультра", "s26u"],
                    "S26+": ["s26+", "s26 plus", "с26+", "с26 плюс"],
                    "S26": ["s26 ", "с26 ", "galaxy s26"],
                    "S25 Edge": ["s25 edge", "s 25 edge", "с25 эдж"],
                    "S25 Ultra": ["s25 ultra", "с25 ультра", "s25u"],
                    "S25 FE": ["s25 fe", "с25 фе"],
                    "S25+": ["s25+", "s25 plus", "с25+", "с25 плюс"],
                    "S25": ["s25 ", "с25 ", "galaxy s25"],
                    "S24 Ultra": ["s24 ultra", "с24 ультра", "s24u"],
                    "S24 FE": ["s24 fe", "с24 фе"],
                    "S24+": ["s24+", "s24 plus", "с24+"],
                    "S24": ["s24 ", "с24 ", "galaxy s24"],
                    "S23 Ultra": ["s23 ultra", "с23 ультра", "s23u"],
                    "S23 FE": ["s23 fe", "с23 фе"],
                    "S23+": ["s23+", "s23 plus", "с23+"],
                    "S23": ["s23 ", "с23 ", "galaxy s23"],
                    "S22 Ultra": ["s22 ultra", "с22 ультра", "s22u"],
                    "S22+": ["s22+", "s22 plus", "с22+"],
                    "S22": ["s22 ", "с22 ", "galaxy s22"],
                    "S21 FE": ["s21 fe", "с21 фе", "s21fe"],
                    "S21 Ultra": ["s21 ultra", "с21 ультра", "s21u"],
                    "S21+": ["s21+", "s21 plus", "с21+"],
                    "S21": ["s21 ", "с21 ", "galaxy s21"],
                }
            },
            "Galaxy A": {
                "aliases": ["galaxy a", "галакси а", "samsung a", "самсунг a", "a15", "a16", "a17", "a25", "a26", "a35", "a36", "a55", "a56"],
                "category": "Телефоны",
                "models": {
                    "A56": ["galaxy a56", "a56", "а56"],
                    "A55": ["galaxy a55", "a55", "а55"],
                    "A36": ["galaxy a36", "a36", "а36"],
                    "A35": ["galaxy a35", "a35", "а35"],
                    "A26": ["galaxy a26", "a26", "а26"],
                    "A17": ["galaxy a17", "a17", "а17"],
                    "A16": ["galaxy a16", "a16", "а16"],
                    "A15": ["galaxy a15", "a15", "а15"],
                }
            },
            "Galaxy Z": {
                "aliases": ["galaxy z", "галакси z", "галакси з", "z flip", "z fold"],
                "category": "Телефоны",
                "models": {
                    "Fold 7": ["fold 7", "фолд 7"],
                    "Fold 6": ["fold 6", "фолд 6"],
                    "Fold 5": ["fold 5", "фолд 5"],
                    "Flip 7": ["flip 7", "флип 7"],
                    "Flip 6": ["flip 6", "флип 6"],
                    "Flip 5": ["flip 5", "флип 5"],
                }
            },
            "Galaxy Tab": {
                "aliases": ["galaxy tab", "галакси таб", "таб самсунг"],
                "category": "Планшеты",
                "models": {
                    "S10 Ultra": ["tab s10 ultra", "таб с10 ультра"],
                    "S10 FE": ["tab s10 fe", "таб с10 фе"],
                    "S10+": ["tab s10+", "таб с10+"],
                    "S10": ["tab s10", "таб с10"],
                    "S9 Ultra": ["tab s9 ultra", "таб с9 ультра"],
                }
            },
            "Galaxy Watch": {
                "aliases": ["galaxy watch", "галакси вотч", "samsung watch", "galaxy active"],
                "category": "Часы",
                "models": {
                    "Ultra": ["watch ultra", "вотч ультра"],
                    "8 Classic": ["watch 8 classic", "8 classic"],
                    "8": ["watch 8", "вотч 8"],
                    "7 Classic": ["watch 7 classic", "7 classic"],
                    "7": ["watch 7", "вотч 7"],
                    "6 Classic": ["watch 6 classic", "series 6 classic", "6 classic"],
                    "6": ["watch 6", "вотч 6"],
                    "5 Pro": ["watch 5 pro", "5 pro"],
                    "5": ["watch 5", "вотч 5"],
                    "FE": ["watch fe", "вотч фе"],
                }
            },
            "Galaxy Buds": {
                "aliases": ["galaxy buds", "samsung buds", "галакси бадс", "бадсы"],
                "category": "Наушники",
                "models": {
                    "4 Pro": ["buds 4 pro", "бадс 4 про"],
                    "4": ["buds4", "buds 4", "бадс 4"],
                    "3 Pro": ["buds 3 pro", "бадс 3 про", "sm-r630"],
                    "3": ["buds 3", "бадс 3"],
                    "FE": ["buds fe", "бадс фе"],
                }
            },
            "Galaxy Fit": {
                "aliases": ["galaxy fit", "галакси фит"],
                "category": "Часы",
                "models": {
                    "3": ["fit 3", "фит 3"],
                }
            },
        }
    },

    "Xiaomi": {
        "aliases": ["xiaomi", "сяоми", "ксиаоми", "ксиоми", "миша", "xiomi", "redmi", "редми", "poco", "поко", "mi ", "black shark"],
        "products": {
            "Xiaomi": {
                "aliases": ["xiaomi", "сяоми", "xiomi"],
                "category": "Телефоны",
                "models": {
                    "17 Ultra": ["xiaomi 17 ultra", "сяоми 17 ультра", "17 ultra"],
                    "17 Pro Max": ["xiaomi 17 pro max", "17 pro max", "17 про макс"],
                    "17 Pro": ["xiaomi 17 pro", "17 pro"],
                    "17": ["xiaomi 17", "сяоми 17"],
                    "15T Pro": ["15t pro", "15т про"],
                    "15T": ["15t ", "15т "],
                    "15 Ultra": ["xiaomi 15 ultra", "сяоми 15 ультра"],
                    "15 Pro": ["xiaomi 15 pro", "сяоми 15 про"],
                    "15": ["xiaomi 15", "сяоми 15"],
                    "14T Pro": ["14t pro", "14т про"],
                    "14T": ["14t ", "14т "],
                    "14 Ultra": ["xiaomi 14 ultra", "сяоми 14 ультра"],
                    "14 Pro": ["xiaomi 14 pro", "сяоми 14 про"],
                    "14": ["xiaomi 14", "сяоми 14"],
                }
            },
            "TV": {
                "aliases": ["xiaomi tv", "tv a pro", "tv a32", "tv a43", "tv a50", "tv a55", "l32", "l43", "l50", "l55", "l65", "l75", "l85", "tv max"],
                "category": "Телевизоры",
                "models": {}
            },
            "Audio": {
                "aliases": ["redmi buds", "mijia smart audio glasses", "bhr08vygl"],
                "category": "Наушники",
                "models": {}
            },
            "Vacuum": {
                "aliases": ["xiaomi vacuum", "vacuum cleaner", "robot vacuum", "truclean"],
                "category": "Пылесосы",
                "models": {}
            },
            "Kitchen": {
                "aliases": ["xiaomi air fryer", "xiaomi dual zone", "xiaomi smart air fryer", "air fryer"],
                "category": "Бытовая техника",
                "models": {}
            },
            "Climate": {
                "aliases": ["xiaomi humidifier", "smart humidifier", "bhr6605eu", "bhr6026eu"],
                "category": "Климатическая техника",
                "models": {}
            },
            "Poco": {
                "aliases": ["poco", "поко"],
                "category": "Телефоны",
                "models": {
                    "F8 Ultra": ["poco f8 ultra", "f8 ultra", "ф8 ультра"],
                    "F7 Pro": ["poco f7 pro", "f7 pro", "ф7 про"],
                    "F7": ["poco f7", "ф7"],
                    "X7 Pro": ["poco x7 pro", "x7 pro", "х7 про"],
                    "X7": ["poco x7", "х7"],
                    "M7 Pro": ["poco m7 pro", "m7 pro"],
                    "M7": ["poco m7", "m7"],
                    "C85": ["poco c85", "c85"],
                    "M8": ["poco m8", "м8"],
                    "F6 Pro": ["poco f6 pro", "f6 pro", "ф6 про"],
                    "F6": ["poco f6", "ф6"],
                }
            },
            "Redmi": {
                "aliases": ["redmi", "редми"],
                "category": "Телефоны",
                "models": {
                    "Note 15 Pro+": ["note 15 pro plus", "note 15 pro+", "нот 15 про плюс"],
                    "Note 15 Pro": ["note 15 pro", "нот 15 про"],
                    "Note 15": ["note 15", "нот 15"],
                    "15": ["redmi 15", "редми 15"],
                    "Note 14 Pro+": ["note 14 pro plus", "note 14 pro+"],
                    "Note 14 Pro": ["note 14 pro"],
                    "Note 14": ["note 14"],
                    "14": ["redmi 14", "редми 14"],
                }
            },
            "Redmi Pad": {
                "aliases": ["redmi pad", "редми пад"],
                "category": "Планшеты",
                "models": {
                    "2 Pro": ["pad 2 pro", "пад 2 про"],
                    "2": ["redmi pad 2", "пад 2"],
                    "SE": ["redmi pad se", "пад се"],
                }
            },
        }
    },

    "Honor": {
        "aliases": ["honor", "хонор", "онор"],
        "products": {
            "Honor": {
                "aliases": ["honor", "хонор"],
                "category": "Телефоны",
                "models": {
                    "Magic 8 Pro": ["magic 8 pro", "мэджик 8 про"],
                    "Magic 7 Pro": ["magic 7 pro", "мэджик 7 про"],
                    "Magic 7": ["magic 7", "мэджик 7"],
                    "Magic V3": ["magic v3", "мэджик в3"],
                    "Magic V2": ["magic v2", "мэджик в2"],
                    "400 Pro": ["400 pro", "400 про"],
                    "400 Lite": ["400 lite", "400 лайт"],
                    "400": ["honor 400", "хонор 400"],
                    "300 Ultra": ["300 ultra", "300 ультра"],
                    "300 Pro": ["300 pro", "300 про"],
                    "300": ["honor 300", "хонор 300"],
                    "200 Pro": ["200 pro", "200 про"],
                    "200 Lite": ["200 lite", "200 лайт"],
                    "200": ["honor 200", "хонор 200"],
                    "X9d": ["x9d"],
                    "X8d": ["x8d"],
                    "X7d": ["x7d"],
                    "X7c": ["x7c"],
                    "X6c": ["x6c"],
                }
            },
        }
    },

    "Huawei": {
        "aliases": ["huawei", "хуавей", "хуавэй", "хуавеи"],
        "products": {
            "Huawei MatePad": {
                "aliases": ["matepad", "мейтпад", "mate pad", "мэйтпад"],
                "category": "Планшеты",
                "models": {
                    "Pro 13.2": ["pro 13.2", "про 13.2"],
                    "Pro 12.2": ["pro 12.2", "про 12.2"],
                    "12X": ["12x", "12 x"],
                    "11.5S": ["11.5s", "11.5 s"],
                    "11.5": ["11.5"],
                    "SE 11": ["se 11", "се 11"],
                }
            },
            "Huawei": {
                "aliases": ["huawei", "хуавей"],
                "category": "Телефоны",

            "Audio": {
                "aliases": ["freebuds", "freeclip", "huawei buds"],
                "category": "Наушники",
                "models": {}
            },

                "models": {
                    "Pura 80 Ultra": ["pura 80 ultra", "пура 80 ультра"],
                    "Pura 80 Pro": ["pura 80 pro", "пура 80 про"],
                    "Pura 80": ["pura 80", "пура 80"],
                    "Pura 70 Ultra": ["pura 70 ultra", "пура 70 ультра"],
                    "Pura 70 Pro": ["pura 70 pro", "пура 70 про"],
                    "Pura 70": ["pura 70", "пура 70"],
                    "Mate X7": ["mate x7", "мейт х7"],
                    "Mate 70 Pro": ["mate 70 pro", "мейт 70 про"],
                    "Mate 70": ["mate 70", "мейт 70"],
                    "Mate X6": ["mate x6", "мейт х6"],
                    "Mate X5": ["mate x5", "мейт х5"],
                    "Nova 14i": ["nova 14i", "нова 14i", "нова 14 i"],
                    "Nova 13 Pro": ["nova 13 pro", "нова 13 про"],
                    "Nova 13": ["nova 13", "нова 13"],
                }
            },
        }
    },

    "Nothing": {
        "aliases": ["nothing", "нафинг", "насинг"],
        "products": {
            "Nothing Phone": {
                "aliases": ["nothing phone", "нафинг фон", "phone ("],
                "category": "Телефоны",
                "models": {
                    "3a Pro": ["3a pro", "3а про"],
                    "3a": ["phone 3a", "фон 3а"],
                    "3": ["phone 3", "фон 3"],
                    "2a Plus": ["2a plus", "2а плюс"],
                    "2a": ["phone 2a", "фон 2а"],
                    "2": ["phone 2", "фон 2"],
                }
            },
        }
    },

    "SanDisk": {
        "aliases": ["sandisk", "сандиск", "sun disk"],
        "products": {
            "Flash Drive": {
                "aliases": ["usb", "type-c", "type c", "флешка", "flash"],
                "category": "Остальное",
                "models": {}
            }
        }
    },
    "Realme": {
        "aliases": ["realme", "рилми", "реалми"],
        "products": {
            "Realme Телефоны": {
                "aliases": ["realme", "gt", "narzo", "rilmi"],
                "category": "Телефоны",
                "models": {}
            }
        }
    },
    "Google": {
        "aliases": ["google", "гугл", "pixel", "пиксель"],
        "products": {
            "Pixel": {
                "aliases": ["pixel", "пиксель"],
                "category": "Телефоны",
                "models": {
                    "11 Pro Fold": ["pixel 11 pro fold", "11 pro fold", "11 про фолд"],
                    "11 Pro XL": ["pixel 11 pro xl", "11 pro xl", "11 про хл"],
                    "11 Pro": ["pixel 11 pro", "пиксель 11 про", "11 про"],
                    "11": ["pixel 11", "пиксель 11"],
                    "10 Pro XL": ["pixel 10 pro xl", "10 pro xl", "10 про хл"],
                    "10 Pro": ["pixel 10 pro", "пиксель 10 про", "10 про"],
                    "10a": ["pixel 10a", "пиксель 10а"],
                    "10": ["pixel 10", "пиксель 10"],
                    "9 Pro XL": ["9 pro xl", "9 про хл"],
                    "9 Pro Fold": ["pixel 9 pro fold", "9 про фолд"],
                    "9 Pro": ["pixel 9 pro", "пиксель 9 про"],
                    "9a": ["pixel 9a", "пиксель 9а"],
                    "9": ["pixel 9", "пиксель 9"],
                    "8 Pro": ["pixel 8 pro", "пиксель 8 про"],
                    "8a": ["pixel 8a", "пиксель 8а"],
                    "8": ["pixel 8", "пиксель 8"],
                    "7 Pro": ["pixel 7 pro", "пиксель 7 про"],
                    "7a": ["pixel 7a", "пиксель 7а"],
                    "7": ["pixel 7", "пиксель 7"],
                }
            },
            "Pixel Watch": {
                "aliases": ["pixel watch", "пиксель вотч", "часы pixel", "часы пиксель"],
                "category": "Часы",
                "models": {
                    "5": ["pixel watch 5", "watch 5", "пиксель вотч 5"],
                    "4": ["watch 4"],
                    "3": ["watch 3"],
                    "2": ["watch 2"]
                }
            },
            "Pixel Tag": {
                "aliases": ["pixel tag", "google pixel tag", "пиксель тег"],
                "category": "Аксессуары",
                "models": {}
            },
        }
    },

    "Sony": {
        "aliases": ["sony", "сони", "ps5", "пс5", "ps4", "пс4", "ps 5", "ps 4",
                    "playstation", "плейстейшн", "плойка", "dualsense", "дуалсенс", "pulse", "пульс"],
        "products": {
            "PlayStation 5": {
                "aliases": ["ps5", "пс5", "playstation 5", "плейстейшн 5",
                            "плойка", "ps 5", "пс 5", "playstation5", "playstation", "плейстейшн"],
                "category": "Консоли",
                "models": {
                    "Pro Digital Edition": ["про диджитал", "pro digital edition", "pro digital"],
                    "Pro": ["ps5 pro", "пс5 про", "ps 5 pro", "pro", "про"],
                    "Slim Digital Edition": ["slim digital", "слим диджитал", "без диска", "digital edition",
                                             "ps5 slim digital", "ps 5 slim digital",
                                             "без дисковода", "без привода"],
                    "Slim Disc Edition": ["slim disc", "слим диск", "slim дисковая", "ps5 slim disc",
                                          "ps 5 slim disc", "дисковая", "с дисководом", "с дисковода", "с приводом",
                                          "slim disk", "disk 1", "disc 1"],
                    "Slim": ["ps5 slim", "пс5 слим", "ps 5 slim", "slim", "слим"],
                }
            },
            "PlayStation 4": {
                "aliases": ["ps4", "пс4", "playstation 4", "плейстейшн 4", "ps 4", "пс 4"],
                "category": "Консоли",
                "models": {
                    "Pro": ["ps4 pro", "пс4 про", "про", "pro"],
                    "Slim": ["ps4 slim", "пс4 слим", "слим", "slim"],
                }
            },
            "PlayStation Portal": {
                "aliases": ["playstation portal", "playstation 5 portal", "portal", "портал"],
                "category": "Консоли",
                "models": {
                    "Remote Player": ["portal", "портал"]
                }
            },
            "PlayStation VR2": {
                "aliases": ["sony vr2", "vr2", "playstation vr", "ps vr", "psvr", "vr 2", "ps5 vr2", "ps vr2"],
                "category": "VR",
                "models": {
                    "VR2 + Horizon": ["horizon", "хорайзон"],
                    "VR2": ["vr2", "vr 2", "ps vr"],
                }
            },
            "DualSense": {
                "aliases": ["dualsense", "дуалсенс", "геймпад", "джойстик", "joystick"],
                "category": "Аксессуары",
                "models": {
                    "Edge": ["edge", "эдж"],
                    "Standard": ["dualsense", "стандарт", "colors"],
                }
            },
            "Pulse Elite": {
                "aliases": ["pulse elite", "пульс элит"],
                "category": "Наушники",
                "models": {
                    "Headphones": ["elite", "элит"],
                }
            },
            "Pulse Explore": {
                "aliases": ["pulse explore", "пульс эксплор", "explore"],
                "category": "Наушники",
                "models": {
                    "Earbuds": ["explore", "эксплор"],
                }
            },
            "PlayStation Accessories": {
                "aliases": ["disc drive", "дисковод", "док станция", "charging station", "док-станция", "подставка", "stand", "вертикальная"],
                "category": "Аксессуары",
                "models": {
                    "Disc Drive PS5 Pro/Slim": ["disc drive", "дисковод"],
                    "Charging Station": ["док станция", "charging station", "зарядная"],
                    "Vertical Stand": ["подставка", "stand", "вертикальная"],
                }
            },
            "PlayStation Games": {
                "aliases": ["игр", "game", "ps5", "пс5"],
                "category": "Игры",
                "models": {
                    "EA FC 26": ["fc26", "fc 26", "fifa"],
                    "GTA V": ["gta v", "gta 5", "гта 5"],
                    "GTA VI": ["gta vi", "gta 6", "гта 6"],
                    "God of War Ragnarok": ["god of war", "ragnarok", "рагнарек"],
                    "Spider-Man Miles Morales": ["spider-man", "человек паук", "miles morales"],
                    "Spider-Man 2": ["spider-man 2", "человек паук 2"],
                    "Sackboy: A Big Adventure": ["sackboy", "сакбой"],
                    "The Last of Us Part 1": ["last of us part 1", "remake"],
                    "The Last of Us Part 2": ["last of us part 2", "remastered", "last of us 2"],
                    "Space Marine 2": ["space marine 2"],
                    "Assassin's Creed Shadows": ["assassins shadows", "assassin", "shadows"],
                    "Atomic Heart": ["atomic heart", "атомик"],
                    "Horizon Forbidden West": ["horizon fest", "horizon", "хорайзен"],
                    "Minecraft": ["minecraft", "майнкрафт"],
                    "It Takes Two": ["it takes two"],
                    "Mortal Kombat 11": ["mk 11", "mortal kombat 11", "мортал комбат 11"],
                    "Mortal Kombat 1": ["mk 1", "mortal kombat 1", "мортал комбат 1"],
                    "Gran Turismo 7": ["gran turismo", "гран туризмо"],
                }
            },
            "PlayStation Subscriptions": {
                "aliases": ["подписка", "playstation plus", "ps plus"],
                "category": "Подписки",
                "models": {
                    "Plus Deluxe": ["deluxe", "делюкс"],
                    "Plus Extra": ["extra", "экстра"],
                    "Plus Essential": ["essential", "эссеншиал"],
                }
            },
            "Sony WH": {
                "aliases": ["wh-1000xm", "wh1000xm", "sony wh"],
                "category": "Наушники",
                "models": {
                    "XM5": ["xm5", "хм5", "1000xm5"],
                    "XM4": ["xm4", "хм4", "1000xm4"],
                }
            },
            "Sony WF": {
                "aliases": ["wf-1000xm", "wf1000xm", "sony wf"],
                "category": "Наушники",
                "models": {
                    "XM5": ["wf-1000xm5", "wf 1000xm5"],
                    "XM4": ["wf-1000xm4", "wf 1000xm4"],
                }
            },
        }
    },

    "Nintendo": {
        "aliases": ["nintendo", "нинтендо", "switch", "свитч"],
        "products": {
            "Switch": {
                "aliases": ["switch", "свитч", "свич"],
                "category": "Консоли",
                "models": {
                    "2": ["switch 2", "свитч 2"],
                    "OLED": ["oled", "олед"],
                    "Lite": ["lite", "лайт"],
                    "V2": ["v2", "rev 2"],
                }
            },
        }
    },

    "Microsoft": {
        "aliases": ["microsoft", "майкрософт", "xbox", "хбокс", "иксбокс"],
        "products": {
            "Xbox": {
                "aliases": ["xbox", "хбокс", "иксбокс"],
                "category": "Консоли",
                "models": {
                    "Series X": ["series x", "серия x", "серия х", "xbox x", "хбокс х", "х 1 tb", "x 1 tb", "х 1tb", "x 1tb"],
                    "Series S": ["series s", "серия s", "серия с", "xbox s", "хбокс с", "хbox s"],
                }
            },
        }
    },

    "Meta": {
        "aliases": ["meta", "мета", "oculus", "окулус", "metaquest"],
        "products": {
            "Quest": {
                "aliases": ["quest", "квест", "meta quest", "oculus quest"],
                "category": "Консоли",
                "models": {
                    "3S": ["quest 3s", "квест 3s", "3s 128", "3s 256"],
                    "3": ["quest 3", "квест 3"],
                    "2": ["quest 2", "квест 2"],
                    "Pro": ["quest pro", "квест про"],
                }
            },
        }
    },

    "Valve": {
        "aliases": ["valve", "steam deck", "стим дек", "steamdeck"],
        "products": {
            "Steam Deck": {
                "aliases": ["steam deck", "стим дек", "steamdeck"],
                "category": "Консоли",
                "models": {
                    "OLED 1TB": ["oled 1tb", "олед 1тб"],
                    "OLED 512GB": ["oled 512", "олед 512"],
                    "OLED": ["oled", "олед"],
                    "LCD 512GB": ["512 gb", "512gb", "512 гб"],
                    "LCD 1TB": ["1 tb", "1tb", "1 тб"],
                    "LCD": ["lcd", "лсд"],
                }
            },
        }
    },

    "Dyson": {
        "aliases": ["dyson", "дайсон"],
        "products": {
            "Dyson": {
                "aliases": ["dyson v", "дайсон v", "dyson gen", "dyson pencilvac",
                            "dyson wash", "dyson on track", "dyson 360"],
                "category": "Пылесосы",
                "models": {
                    "V16S Piston Animal": ["v16s piston", "v16s", "sv53a"],
                    "V16 Piston Animal": ["v16 piston", "v16", "sv53"],
                    "V15S Detect Submarine": ["v15s detect submarine", "v15s detect", "v15s"],
                    "V15 Detect Absolute": ["v15 detect absolute", "v15 sv47", "sv47"],
                    "V15 Detect": ["v15 detect", "в15 детект"],
                    "V12 Detect Slim Absolute": ["v12 detect slim absolute", "v12 sv46", "sv46"],
                    "V12 Detect Slim": ["v12 detect slim", "v12 detect", "v12s detect slim", "v12s detect", "v12s"],
                    "V10 Cyclone Absolute": ["v10 cyclone absolute", "v10 cyclone"],
                    "V10 Cyclone": ["v10 cyclone", "v10"],
                    "V8 Absolute": ["v8 absolute", "v8 absolute sv25"],
                    "V8 Advanced": ["v8 advanced", "v8 advanced sv25"],
                    "V8": ["v8 cyclone", "v8"],
                    "Gen5 Detect Absolute": ["gen5 detect absolute", "gen5 sv23", "sv23"],
                    "Gen5 Detect": ["gen5detect", "gen5 detect"],
                    "Gen5": ["gen5", "ген5"],
                    "PencilVac Fluffycone": ["pencilvac", "fluffycone"],
                    "Wash G1": ["wash g1"],
                    "On Track": ["on track"],
                }
            },
            "Dyson Robot": {
                "aliases": ["dyson spot", "dyson 360", "dyson robot"],
                "category": "Роботы-пылесосы",
                "models": {
                    "Spot+Scrub AI": ["spot+scrub", "spot scrub", "spot+scrub ai"],
                    "360 Robot RB03": ["360 robot", "rb03"],
                }
            },
            "Dyson Hair Dryer": {
                "aliases": ["dyson hd", "дайсон фен", "supersonic", "суперсоник"],
                "category": "Фены",
                "models": {
                    "HD18 Supersonic R Pro": ["hd18", "hd 18", "supersonic r pro"],
                    "HD17 Supersonic R": ["hd17", "hd 17", "supersonic r "],
                    "HD16 Supersonic Nural": ["hd16", "hd 16", "supersonic nural"],
                    "HD15": ["hd15", "hd 15"],
                    "HD08 Lite": ["hd08 lite", "hd08lite"],
                    "HD08 Supersonic": ["hd08", "hd 08"],
                    "HD07": ["hd07", "hd 07"],
                }
            },
            "Dyson Styler": {
                "aliases": ["dyson hs", "dyson ht", "airwrap", "эйрврап", "airstrait",
                            "hs09", "hs08", "hs05", "hs07", "ht01", "coanda"],
                "category": "Стайлеры",
                "models": {
                    "HS09 Coanda 2x": ["hs09 coanda", "hs09"],
                    "HS08 Airwrap Complete Long": ["hs08 airwrap", "hs08", "hs 08"],
                    "HS07 Corrale": ["hs07 corrale", "hs07", "hs 07", "corrale"],
                    "HS05 Airwrap Complete Long": ["hs05 airwrap", "hs05", "hs 05"],
                    "HT01 Airstrait": ["ht01 airstrait", "ht01", "ht 01", "airstrait", "эйрстрейт"],
                    "Airwrap": ["airwrap", "эйрврап"],
                }
            },
            "Dyson Air": {
                "aliases": ["dyson ph", "dyson hushjet", "hushjet", "dyson purifier",
                            "dyson humidify", "dyson cool"],
                "category": "Очистители воздуха",
                "models": {
                    "PH05 Humidify+Cool": ["ph05", "ph 05", "humidify"],
                    "HushJet Purifier Compact SP01": ["hushjet", "sp01"],
                }
            },
            "Dyson Hand Dryer": {
                "aliases": ["dyson hand dryer", "dyson airblade", "hu02"],
                "category": "Сушилки для рук",
                "models": {
                    "HU02 Airblade": ["hu02", "airblade", "hand dryer"],
                }
            },
        }
    },

    "Logitech": {
        "aliases": ["logitech", "логитек", "логитех"],
        "products": {
            "Logitech": {
                "aliases": ["logitech", "логитек", "z150", "z313", "g pro", "g435",
                            "g321", "h110", "h111", "h390", "h540"],
                "category": "Периферия",
                "models": {}
            },
        }
    },

    "Anker": {
        "aliases": ["anker", "анкер", "soundcore"],
        "products": {
            "Soundcore": {
                "aliases": ["soundcore", "саундкор", "boom 3i", "select go", "h30i",
                            "k20i", "liberty", "p41i", "r60i", "sport x20"],
                "category": "Наушники",
                "models": {
                    "Liberty 4 Pro": ["liberty 4 pro"],
                    "Liberty 4 NC": ["liberty 4 nc"],
                    "Space One": ["space one"],
                    "Motion Boom Plus": ["motion boom plus"],
                    "Motion 300": ["motion 300"],
                }
            },
        }
    },

    "Marshall": {
        "aliases": ["marshall", "маршал", "маршалл"],
        "products": {
            "Marshall": {
                "aliases": ["marshall", "маршал"],
                "category": "Наушники",
                "models": {
                    "Major V": ["major v", "major 5", "мэйджор 5"],
                    "Major IV": ["major iv", "major 4", "мэйджор 4"],
                    "Minor IV": ["minor iv", "minor 4", "минор 4"],
                    "Motif II ANC": ["motif ii", "motif 2", "мотиф"],
                    "Monitor III ANC": ["monitor iii", "monitor 3", "монитор 3"],
                    "Tufton": ["tufton", "тафтон"],
                    "Emberton II": ["emberton ii", "emberton 2", "эмбертон"],
                }
            },
        }
    },

    "JBL": {
        "aliases": ["jbl", "джбл", "джибиэль"],
        "products": {
            "Partybox": {
                "aliases": ["partybox", "патибокс"],
                "category": "Акустика",
                "models": {
                    "Encore Essential": ["encore essential"],
                    "On The Go": ["on the go"],
                    "110": ["110"],
                    "120": ["120"],
                    "310": ["310"],
                    "320": ["320"],
                    "520": ["520"],
                    "710": ["710"],
                    "1000": ["1000"],
                }
            },
            "PartyLight": {
                "aliases": ["partylight", "party light"],
                "category": "Акустика",
                "models": {
                    "Beam": ["beam", "бим"]
                }
            },
            "JBL Boombox": {
                "aliases": ["boombox", "бумбокс"],
                "category": "Акустика",
                "models": {
                    "3": ["boombox 3", "boombox3"],
                    "4": ["boombox 4", "boombox4"]
                }
            },
            "JBL Charge": {
                "aliases": ["charge", "чардж"],
                "category": "Акустика",
                "models": {
                    "5": ["charge 5", "charge5"],
                    "6": ["charge 6", "charge6"]
                }
            },
            "JBL Flip": {
                "aliases": ["flip", "флип"],
                "category": "Акустика",
                "models": {
                    "6": ["flip 6", "flip6"],
                    "7": ["flip 7", "flip7"]
                }
            },
            "JBL Clip": {
                "aliases": ["clip", "клип"],
                "category": "Акустика",
                "models": {
                    "4": ["clip 4", "clip4"],
                    "5": ["clip 5", "clip5"]
                }
            },
            "JBL Go": {
                "aliases": ["jbl go", "jbl го"],
                "category": "Акустика",
                "models": {
                    "3": ["jbl go 3", "go 3", "го 3", "гоу 3"],
                    "4": ["jbl go 4", "go 4", "го 4", "гоу 4"]
                }
            },
            "JBL Xtreme": {
                "aliases": ["xtreme", "экстрим"],
                "category": "Акустика",
                "models": {
                    "3": ["jbl xtreme 3", "xtreme 3", "xtreme3"],
                    "4": ["jbl xtreme 4", "xtreme 4", "xtreme4"]
                }
            },
            "JBL Soundbar": {
                "aliases": ["soundbar", "саундбар"],
                "category": "Акустика",
                "models": {
                    "120": ["120"],
                    "1300": ["1300"]
                }
            },
            "Earphones": {
                "aliases": ["наушники jbl", "jbl наушники", "tws", "quantum", "tour", "tune", " jbl live", "live "],
                "category": "Наушники",
                "models": {
                    "Tour Pro": ["tour pro", "тур про"],
                    "Tour One": ["tour one", "тур ван"],
                    "Tune Beam": ["tune beam", "тюн бим"],
                    "Live Pro": ["live pro", "лайв про"],
                }
            },
            "Аксессуары JBL": {
                "aliases": ["микрофоны", "микрофон", "microphone", "pm100", "доп батарея", "батарея"],
                "category": "Аксессуары",
                "models": {}
            }
        }
    },

    "Bose": {
        "aliases": ["bose", "боуз", "боз"],
        "products": {
            "Bose": {
                "aliases": ["bose", "боуз"],
                "category": "Наушники",
                "models": {
                    "QC Ultra Headphones": ["qc ultra headphones", "qc ultra наушники"],
                    "QC Ultra Earbuds": ["qc ultra earbuds", "qc ultra затычки"],
                    "QC45": ["qc45", "qc 45"],
                    "700": ["bose 700"],
                    "SoundLink Max": ["soundlink max"],
                    "SoundLink Flex": ["soundlink flex"],
                }
            },
        }
    },

    "Beats": {
        "aliases": ["beats", "битс", "powerbeats", "beats solo", "beats studio", "beats fit"],
        "products": {
            "Наушники": {
                "aliases": ["beats", "powerbeats", "beats solo", "beats studio",
                            "beats fit", "beats flex", "beats pill"],
                "category": "Наушники",
                "models": {
                    "Studio Pro": ["studio pro"],
                    "Solo 4": ["solo 4"],
                    "Solo Buds": ["solo buds"],
                    "Fit Pro": ["fit pro"],
                    "Powerbeats Pro 2": ["powerbeats pro 2", "powerbeats 2"],
                    "Pill": ["beats pill", "pill+"],
                }
            }
        }
    },

    "Garmin": {
        "aliases": ["garmin", "гармин"],
        "products": {
            "Garmin Fenix": {
                "aliases": ["fenix", "феникс"],
                "category": "Часы",
                "models": {"8 Pro": ["8 pro"], "8": ["8"], "7 Pro": ["7 pro"], "7": ["7"]}
            },
            "Garmin Tactix": {
                "aliases": ["tactix", "тактикс"],
                "category": "Часы",
                "models": {"8": ["8"], "7": ["7"]}
            },
            "Garmin Venu": {
                "aliases": ["venu", "вену"],
                "category": "Часы",
                "models": {"X1": ["x1"], "4": ["4"], "3": ["3"], "2": ["2"]}
            },
            "Garmin Forerunner": {
                "aliases": ["forerunner", "форераннер", "fore runner"],
                "category": "Часы",
                "models": {
                    "55": ["55"], "165 Music": ["165 music", "165 m", "165m"], "165": ["165"], 
                    "265": ["265"], "570": ["570"], "965": ["965"], "970": ["970"]
                }
            },
            "Garmin Instinct": {
                "aliases": ["instinct", "инстинкт"],
                "category": "Часы",
                "models": {"3": ["3"], "Crossover": ["crossover"], "E": ["e ", "e\t", "instinct e "], "2": ["2"]}
            },
            "Garmin Lily": {
                "aliases": ["lily", "лили"],
                "category": "Часы",
                "models": {"2 Active": ["2 active"], "2": ["2"]}
            },
            "Garmin Marq": {
                "aliases": ["marq", "марк"],
                "category": "Часы",
                "models": {
                    "Gen 2": ["gen2", "gen 2", "gen2 athlete", "gen2 adventurer", "commander"],
                    "2": ["marq 2 ", "marq 2\t", "2 aviator"]
                }
            },
            "Garmin HRM": {
                "aliases": ["hrm", "пульсометр"],
                "category": "Аксессуары",
                "models": {"200": ["200"], "600": ["600"]}
            },
            "Garmin Index": {
                "aliases": ["index sleep", "sleep monitor", "sleep moniror"],
                "category": "Аксессуары",
                "models": {}
            }
        }
    },

    "DJI": {
        "aliases": ["dji", "джи", "mavic", "osmo", "dji mini"],
        "products": {
            "Drones": {
                "aliases": ["mavic", "мавик", "dji mini", "air 3", "avata"],
                "category": "Дроны",
                "models": {
                    "Mini 4 Pro": ["mini 4 pro", "мини 4 про"],
                    "Mini 3 Pro": ["mini 3 pro", "мини 3 про"],
                    "Mini 3": ["mini 3", "мини 3"],
                    "Mavic 4 Pro": ["mavic 4 pro", "мавик 4 про"],
                    "Mavic 3 Pro": ["mavic 3 pro", "мавик 3 про"],
                    "Mavic 3 Classic": ["mavic 3 classic", "3 classic"],
                    "Mavic 3": ["mavic 3", "мавик 3"],
                    "Air 3": ["air 3", "эир 3"],
                    "Avata 2": ["avata 2", "авата 2"],
                }
            },
            "Action Cameras": {
                "aliases": ["action", "экшен камера", "osmo action", "osmo pocket", "pocket 3"],
                "category": "Фототехника",
                "models": {
                    "Osmo Pocket 3": ["pocket 3", "osmo pocket 3", "покет 3"],
                    "Action 5 Pro": ["action 5 pro", "экшн 5 про"],
                    "Action 4": ["action 4", "экшен 4"],
                    "Action 3": ["action 3", "экшен 3"],
                }
            },
            "Gimbals": {
                "aliases": ["osmo mobile", "ronin", "rs 3", "rs 4", "gimbal", "стабилизатор"],
                "category": "Фототехника",
                "models": {
                    "OM 6": ["om 6", "osmo mobile 6"],
                    "RS 4": ["rs 4", "ronin 4"],
                    "RS 3": ["rs 3", "ronin 3"],
                }
            },
        }
    },

    "GoPro": {
        "aliases": ["gopro", "гопро", "go pro", "hero"],
        "products": {
            "GoPro Hero": {
                "aliases": ["hero", "хиро", "gopro"],
                "category": "Фототехника",
                "models": {
                    "13 Black": ["13 black", "hero 13"],
                    "12 Black": ["12 black", "hero 12"],
                    "11 Black": ["11 black", "hero 11"],
                    "10 Black": ["10 black", "hero 10"],
                }
            },
        }
    },

    "Oculus": {
        "aliases": ["oculus", "окулус", "meta quest", "мета квест", "quest"],
        "products": {
            "Meta Quest": {
                "aliases": ["quest", "квест", "oculus"],
                "category": "Консоли",
                "models": {
                    "3S": ["3s"],
                    "3": ["quest 3", "квест 3"],
                    "2": ["quest 2", "квест 2"],
                    "Pro": ["quest pro", "про"],
                }
            },
        }
    },

    "Ray-Ban": {
        "aliases": ["ray-ban", "ray ban", "rayban", "рэй бэн", "рейбан"],
        "products": {
            "Ray-Ban Meta": {
                "aliases": ["ray-ban meta", "ray ban meta", "rayban meta", "очки ray-ban", "очки ray ban", "ray-ban gen", "rayban gen", "ray ban gen"],
                "category": "Остальное",
                "models": {
                    "Wayfarer Gen 2": ["wayfarer gen 2", "wayfarer (gen 2)", "wayfarer 2", "gen2 wayfarer"],
                    "Gen 1": ["gen1", "gen 1", "rw4010", "rw4008", "rw4006", "rw4004"],
                    "Wayfarer": ["wayfarer", "вэйфарер"],
                    "Headliner": ["headliner", "хедлайнер"],
                    "Skyler": ["skyler", "скайлер"],
                }
            },
        }
    },

    "Яндекс": {
        "aliases": ["яндекс", "yandex", "станция", "station", "yndx", "алиса", "alisa", "колонка"],
        "products": {
            "TV": {
                "aliases": ["яндекс тв", "тв станция", "yndx tv", "телевизор яндекс"],
                "category": "Телевизоры",
                "models": {}
            },
            "Яндекс Станция": {
                "aliases": [
                    "яндекс станция", "станция мини", "станция", "алиса", "колонка алиса",
                    "яндекс лайт", "яндекс миди", "яндекс макс", "яндекс мини",
                    "яндекс стрит", "яндекс дуо", "яндекс 3", "яндекс lite",
                    "yandex station", "yandex mini", "yandex max"
                ],
                "category": "Умный дом",
                "models": {
                    "Дуо Макс": ["дуо макс", "duo max"],
                    "Дуо": ["дуо", "duo"],
                    "Миди": ["миди", "midi"],
                    "Стрит": ["стрит", "street"],
                    "3": ["станция 3", "яндекс 3"],
                    "Макс": ["макс", "max", "станция макс"],
                    "Мини 3 Про": ["мини 3 про", "мини 3про", "3про", "3 про"],
                    "Мини 3": ["мини 3 с часами", "мини 3"],
                    "Мини 2": ["мини 2"],
                    "Лайт 2": ["лайт 2", "station light 2", "станция лайт 2"],
                    "Лайт": ["лайт", "станция лайт"],
                }
            },
        }
    },

    "Fujifilm": {
        "aliases": ["fujifilm", "фуджифильм", "fuji", "фуджи"],
        "products": {
            "Instax": {
                "aliases": ["instax", "инстакс"],
                "category": "Фототехника",
                "models": {
                    "Wide Evo": ["wide evo", "вайд эво"],
                    "Mini Evo": ["mini evo", "мини эво"],
                    "Mini 12": ["mini 12", "мини 12"],
                    "Mini 99": ["mini 99", "мини 99"],
                    "Square SQ40": ["sq40", "square sq40"],
                }
            },
        }
    },

    "Kodak": {
        "aliases": ["kodak", "кодак"],
        "products": {
            "Kodak": {
                "aliases": ["kodak", "кодак"],
                "category": "Фототехника",
                "models": {
                    "Funsaver 27": ["funsaver 27", "фансейвер"],
                    "M35": ["kodak m35"],
                }
            },
        }
    },

    "Roborock": {
        "aliases": ["roborock", "роборок"],
        "products": {
            "Roborock": {
                "aliases": ["roborock", "роборок"],
                "category": "Бытовая техника",
                "models": {
                    "S8 MaxV Ultra": ["s8 maxv ultra", "с8 максв ультра"],
                    "S8 Pro Ultra": ["s8 pro ultra"],
                    "Q Revo MaxV": ["q revo maxv"],
                    "Qrevo Master": ["qrevo master"],
                }
            },
        }
    },

    "iRobot": {
        "aliases": ["irobot", "айробот"],
        "products": {
            "Roomba": {
                "aliases": ["roomba", "румба"],
                "category": "Бытовая техника",
                "models": {
                    "j9+": ["j9+", "j9 plus"],
                    "Combo j7+": ["combo j7+", "комбо j7"],
                }
            },
        }
    },

    "Bang & Olufsen": {
        "aliases": ["bang & olufsen", "bang&olufsen", "b&o", "beoplay", "beosound", "бэнг олуфсен"],
        "products": {
            "B&O": {
                "aliases": ["beoplay", "beosound", "b&o", "beoplay portal"],
                "category": "Наушники",
                "models": {
                    "Beoplay H100": ["beoplay h100", "h100"],
                    "Beoplay H95": ["beoplay h95", "h95"],
                    "Beoplay EX": ["beoplay ex"],
                    "Beosound A5": ["beosound a5"],
                }
            },
        }
    },

    "Bowers & Wilkins": {
        "aliases": ["bowers & wilkins", "bowers&wilkins", "bowers", "b&w", "боуэрс"],
        "products": {
            "Bowers": {
                "aliases": ["px7", "px8", "px6", "pi5", "pi6", "pi7", "pi8"],
                "category": "Наушники",
                "models": {
                    "Px8": ["px8"],
                    "Px7 S3": ["px7 s3"],
                    "Px7 S2e": ["px7 s2e", "px7 s2"],
                    "Pi8": ["pi8"],
                    "Pi7 S2": ["pi7 s2", "pi7"],
                    "Pi6": ["pi6"],
                }
            },
        }
    },

    "Steam": {
        "aliases": ["steam", "стим"],
        "products": {
            "Steam Deck": {
                "aliases": ["steam deck", "стим дек"],
                "category": "Консоли",
                "models": {
                    "OLED 1TB": ["deck oled 1tb", "дек олед 1тб"],
                    "OLED 512GB": ["deck oled 512", "дек олед 512"],
                    "LCD": ["deck lcd", "дек лсд"],
                }
            },
        }
    },

    "Крипта": {
        "aliases": ["usdt", "юсдт", "tether", "btc", "биткоин", "bitcoin", "eth", "эфириум", "ethereum",
                    "ton", "тонкоин", "bnb", "бнб", "sol", "солана", "solana", "trx",
                    "usdc", "юсдс", "нотcoin", "крипт", "crypto", "криптовалют"],
        "products": {
            "USDT": {
                "aliases": ["usdt", "юсдт", "тезер", "tether", "usdt trc", "usdt erc", "usdt ton"],
                "category": "Крипта",
                "models": {
                    "TRC20": ["trc20", "trc-20", "трх20", "трс20", "trc 20"],
                    "ERC20": ["erc20", "erc-20", "erc 20"],
                    "TON": ["usdt ton", "ton network"],
                }
            },
            "Bitcoin": {
                "aliases": ["btc", "биткоин", "bitcoin", "битка", "бтс", "btc/usdt"],
                "category": "Крипта",
                "models": {}
            },
            "Ethereum": {
                "aliases": ["eth", "эфириум", "эфир", "ethereum", "eth/usdt"],
                "category": "Крипта",
                "models": {}
            },
            "TON": {
                "aliases": ["ton", "тон", "toncoin", "тонкоин", "ton/usdt"],
                "category": "Крипта",
                "models": {}
            },
            "BNB": {
                "aliases": ["bnb", "бнб", "binance coin"],
                "category": "Крипта",
                "models": {}
            },
            "Solana": {
                "aliases": ["sol", "солана", "solana", "sol/usdt"],
                "category": "Крипта",
                "models": {}
            },
            "TRX": {
                "aliases": ["trx", "трх"],
                "category": "Крипта",
                "models": {}
            },
            "USDC": {
                "aliases": ["usdc", "юсдс", "usd coin"],
                "category": "Крипта",
                "models": {}
            },
            "NOT": {
                "aliases": ["notcoin", "ноткоин", "not coin"],
                "category": "Крипта",
                "models": {}
            },
        }
    },
    "Canon": {
        "aliases": ["canon", "кэнон", "кэнн"],
        "products": {
            "EOS R": {
                "aliases": ["eos r", "эос р", "canon r", "кэнон r"],
                "category": "Фототехника",
                "models": {
                    "R5 Mark II": ["r5 mark ii", "r5 mark 2", "r5ii", "r5 ii"],
                    "R5": ["eos r5", "r5"],
                    "R6 Mark II": ["r6 mark ii", "r6 mark 2", "r6ii", "r6 ii"],
                    "R6": ["eos r6", "r6"],
                    "R8": ["eos r8", "r8"],
                    "R50": ["eos r50", "r50"],
                    "R100": ["eos r100", "r100"],
                    "R3": ["eos r3", "r3"],
                    "R7": ["eos r7", "r7"],
                    "R10": ["eos r10", "r10"],
                }
            },
            "EOS DSLR": {
                "aliases": ["eos 5d", "eos 6d", "eos 7d", "eos 90d", "eos 80d", "eos 77d",
                            "eos 5d mark", "eos 6d mark", "5d mark", "6d mark", "90d"],
                "category": "Фототехника",
                "models": {
                    "5D Mark IV": ["5d mark iv", "5d mark 4", "5div"],
                    "5D Mark III": ["5d mark iii", "5d mark 3", "5diii", "mark 3", "mark iii"],
                    "6D Mark II": ["6d mark ii", "6d mark 2", "6dii"],
                    "7D Mark II": ["7d mark ii", "7d mark 2"],
                    "90D": ["eos 90d", "90d"],
                    "80D": ["eos 80d", "80d"],
                }
            },
            "PowerShot": {
                "aliases": ["powershot", "паuershot", "sx740", "sx730", "sx620", "g7x", "g7 x",
                            "canon sx", "canon g7"],
                "category": "Фототехника",
                "models": {
                    "SX740 HS": ["sx740hs", "sx740 hs", "sx740"],
                    "SX730 HS": ["sx730hs", "sx730 hs", "sx730"],
                    "SX620 HS": ["sx620hs", "sx620"],
                    "G7 X Mark III": ["g7x mark iii", "g7x mark 3", "g7x iii", "g7 x mark iii"],
                    "G7 X Mark II": ["g7x mark ii", "g7x mark 2", "g7x ii", "g7 x mark ii"],
                    "G7 X": ["g7x", "g7 x"],
                }
            },
        }
    },

    "Nikon": {
        "aliases": ["nikon", "никон"],
        "products": {
            "Nikon Z": {
                "aliases": ["nikon z", "никон z", "nikon zf", "nikon zfc"],
                "category": "Фототехника",
                "models": {
                    "Z9": ["nikon z9", "z9"],
                    "Z8": ["nikon z8", "z8"],
                    "Z6 III": ["z6 iii", "z6iii", "z6 3"],
                    "Z6 II": ["z6 ii", "z6ii", "z6 2"],
                    "Z7 II": ["z7 ii", "z7ii", "z7 2"],
                    "Z50 II": ["z50 ii", "z50ii"],
                    "Z50": ["nikon z50", "z50"],
                    "Zf": ["nikon zf", "zf"],
                    "Zfc": ["nikon zfc", "zfc"],
                }
            },
            "Nikon DSLR": {
                "aliases": ["nikon d", "d850", "d780", "d750", "d7500", "d5600", "d3500"],
                "category": "Фототехника",
                "models": {
                    "D850": ["nikon d850", "d850"],
                    "D780": ["nikon d780", "d780"],
                    "D750": ["nikon d750", "d750"],
                    "D7500": ["nikon d7500", "d7500"],
                    "D5600": ["nikon d5600", "d5600"],
                }
            },
        }
    },

    "Hisense": {
        "aliases": ["hisense", "хайсенс"],
        "products": {
            "TV": {
                "aliases": ["hisense ", "hisense tv", "тв hisense", "hisense 100", "hisense 32", "hisense 40", "hisense 43", "hisense 50", "hisense 55", "hisense 65", "hisense e7q", "hisense u8q"],
                "category": "Телевизоры",
                "models": {}
            },
            "Акустика": {
                "aliases": ["party rocker one", "party rocket", "party thunder", "hisense ax", "hisense hs", "hisense ht"],
                "category": "Акустика",
                "models": {}
            }
        }
    },
    "LG": {
        "aliases": ["lg", "элджи"],
        "products": {
            "TV": {
                "aliases": ["lg ", "lg tv", "oled", "qned", "nano", "lg 100", "lg 86", "lg 83", "lg 77", "lg 75", "lg 65", "lg 55", "lg 50", "lg 43", "lg 42", "lg 32"],
                "category": "Телевизоры",
                "models": {}
            }
        }
    },
    "Topdevice": {
        "aliases": ["topdevice", "топдевайс"],
        "products": {
            "TV": {
                "aliases": ["topdevice", "tdtv"],
                "category": "Телевизоры",
                "models": {}
            }
        }
    },
    "ВК ASRock": {
        "aliases": ["asrock"],
        "products": {
            "GPU": {
                "aliases": ["asrock", "arc b580", "b580", "arc b570", "b570"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "ВК Gigabyte": {
        "aliases": ["gigabyte", "гигабайт"],
        "products": {
            "GPU": {
                "aliases": ["gigabyte"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "ВК Inno3D": {
        "aliases": ["inno3d"],
        "products": {
            "GPU": {
                "aliases": ["inno3d"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "ВК MAXSUN": {
        "aliases": ["maxsun"],
        "products": {
            "GPU": {
                "aliases": ["maxsun"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "ВК MSI": {
        "aliases": ["msi"],
        "products": {
            "GPU": {
                "aliases": ["msi", "geforce rtx msi", "msi rtx"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "ВК Palit": {
        "aliases": ["palit"],
        "products": {
            "GPU": {
                "aliases": ["palit"],
                "category": "Видеокарты",
                "models": {}
            }
        }
    },
    "AMD": {
        "aliases": ["amd", "ryzen", "райзен", "амд"],
        "products": {
            "CPU": {
                "aliases": ["amd", "ryzen"],
                "category": "Процессоры",
                "models": {}
            }
        }
    },
    "Intel": {
        "aliases": ["intel", "интел", "core i3", "core i5", "core i7", "core i9", "core ultra", "lga1700", "lga1851"],
        "products": {
            "CPU": {
                "aliases": ["intel", "core i", "core ultra"],
                "category": "Процессоры",
                "models": {}
            }
        }
    },
    "LEGO": {
        "aliases": ["lego", "лего"],
        "products": {
            "LEGO": {
                "aliases": ["lego", "лего", "technic", "техник"],
                "category": "Игрушки",
                "models": {}
            }
        }
    },
    "PLAUD": {
        "aliases": ["plaud", "плауд"],
        "products": {
            "Plaud": {
                "aliases": ["plaud", "note pro", "notepin"],
                "category": "Аксессуары",
                "models": {}
            }
        }
    },
    "TECNO": {
        "aliases": ["tecno", "техно"],
        "products": {
            "TECNO": {
                "aliases": ["tecno", "megabook", "мегабук"],
                "category": "Телефоны",
                "models": {}
            }
        }
    },
    "Harman Kardon": {
        "aliases": ["harman kardon", "harman", "onyx studio", "aura studio",
                    "go+play", "soundsticks", "citation", "харман кардон"],
        "products": {
            "Speaker": {
                "aliases": ["onyx studio", "aura studio", "go+play", "soundsticks",
                            "citation", "harman"],
                "category": "Акустика",
                "models": {
                    "Onyx Studio 9": ["onyx studio 9", "onyx 9"],
                    "Onyx Studio 8": ["onyx studio 8", "onyx 8"],
                    "Aura Studio 5": ["aura studio 5", "aura 5"],
                    "Aura Studio 4": ["aura studio 4", "aura 4"],
                }
            }
        }
    },
    "Devialet": {
        "aliases": ["devialet", "девиалет"],
        "products": {
            "Speakers": {
                "aliases": ["devialet", "phantom", "astra", "opera de paris", "light pearl", "deep forest"],
                "category": "Акустика",
                "models": {}
            }
        }
    },
    "Saeco": {
        "aliases": ["saeco"],
        "products": {
            "Coffee": {
                "aliases": ["saeco", "phedra", "magic m1"],
                "category": "Кофемашины",
                "models": {}
            }
        }
    },
    "Kitfort": {
        "aliases": ["kitfort", "китфорт"],
        "products": {
            "Tech": {
                "aliases": ["kitfort", "kt-"],
                "category": "Бытовая техника",
                "models": {}
            }
        }
    },
    "Ballu": {
        "aliases": ["ballu", "баллу"],
        "products": {
            "Climate": {
                "aliases": ["ballu", "apollo", "solo turbo", "eclipse", "orbis", "igreen", "platinum", "artendo", "brief", "cetrion", "rodon", "bhg", "bhp", "bsag", "bsui", "bwh", "gwh", "bif"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Denzel": {
        "aliases": ["denzel", "дензел"],
        "products": {
            "Climate": {
                "aliases": ["denzel", "hybridx", "xce-"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Sony Sound": {
        "aliases": ["sony"],
        "products": {
            "Soundbars": {
                "aliases": ["sony ht-", "ht-g700", "ht-s20r", "ht-s400", "ht-s500rf", "ht-s700rf"],
                "category": "Саундбары",
                "models": {}
            }
        }
    },
    "Electrolux": {
        "aliases": ["electrolux", "электролюкс"],
        "products": {
            "Climate": {
                "aliases": ["electrolux", "eacs", "npx", "air stream", "ewh", "gwh", "eafs", "efp/w"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Royal Thermo": {
        "aliases": ["royal thermo"],
        "products": {
            "Climate": {
                "aliases": ["royal thermo", "rwh", "gwh 10", "gwh 11"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "СHiQ": {
        "aliases": ["chiq"],
        "products": {
            "Climate": {
                "aliases": ["chiq", "csdh-"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Hommyn": {
        "aliases": ["hommyn"],
        "products": {
            "Climate": {
                "aliases": ["hommyn"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Ac Electric": {
        "aliases": ["ac electric"],
        "products": {
            "Climate": {
                "aliases": ["ac electric", "ace-07"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "MTX": {
        "aliases": ["mtx"],
        "products": {
            "Climate": {
                "aliases": ["mtx", "fh-3000", "och-1000"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Firelight": {
        "aliases": ["firelight"],
        "products": {
            "Climate": {
                "aliases": ["firelight", "bfp/p"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Sharp": {
        "aliases": ["sharp", "шарп"],
        "products": {
            "Climate": {
                "aliases": ["sharp fz", "fz-d60hfe", "fz-d60dfe"],
                "category": "Климатическая техника",
                "models": {}
            }
        }
    },
    "Vention": {
        "aliases": ["vention"],
        "products": {
            "Audio": {
                "aliases": ["vention", "nbks0"],
                "category": "Наушники",
                "models": {}
            }
        }
    },
    "A4Tech": {
        "aliases": ["a4tech", "fstyler"],
        "products": {
            "Audio": {
                "aliases": ["a4tech", "fstyler", "fh100", "fh100i"],
                "category": "Наушники",
                "models": {}
            }
        }
    },
    "Fifine": {
        "aliases": ["fifine"],
        "products": {
            "Audio": {
                "aliases": ["fifine", "h9", "ampligame", "a6t", "a8", "am8", "k669"],
                "category": "Наушники",
                "models": {}
            }
        }
    },
    "Mad Catz": {
        "aliases": ["mad catz"],
        "products": {
            "Audio": {
                "aliases": ["mad catz", "p.i.l.o.t."],
                "category": "Наушники",
                "models": {}
            }
        }
    },
    "Dreame": {
        "aliases": ["dreame"],
        "products": {
            "Vacuum": {
                "aliases": ["dreame", "h12s"],
                "category": "Пылесосы",
                "models": {}
            }
        }
    },
    "Tineco": {
        "aliases": ["tineco"],
        "products": {
            "Vacuum": {
                "aliases": ["tineco", "icarpet", "ifloor"],
                "category": "Пылесосы",
                "models": {}
            }
        }
    },

    "TBS": {
        "aliases": ["tbs"],
        "products": {
            "Drone": {
                "aliases": ["tbs 2 pro"],
                "category": "Дроны",
                "models": {}
            }
        }
    },
    "Insta360": {
        "aliases": ["insta360", "insta 360", "инста"],
        "products": {
            "Camera": {
                "aliases": ["insta360", "insta 360"],
                "category": "Камеры",
                "models": {}
            }
        }
    },
}


# ===== КАТЕГОРИИ =====
CATEGORIES = {
    "📱 Телефоны": "Телефоны",
    "🎧 Наушники": "Наушники",
    "⌚ Часы": "Часы",
    "🎮 Консоли": "Консоли",
    "📟 Планшеты": "Планшеты",
    "💻 Компьютеры": "Компьютеры",
    "🏠 Умный дом": "Умный дом",
    "🔌 Бытовая техника": "Бытовая техника",
    "📷 Фототехника": "Фототехника",

    "🖥️ Видеокарты": "Видеокарты",
    "⚙️ Процессоры": "Процессоры",
    "❄️ Климатическая техника": "Климатическая техника",
    "🚿 Водонагреватели": "Водонагреватели",
    "☕ Кофемашины": "Кофемашины",
    "🔊 Акустика": "Акустика",

    "📸 Камеры": "Камеры",
    "🚁 Дроны": "Дроны",
    "🎮 Аксессуары": "Аксессуары",
    # Dyson subcategories
    "🧹 Пылесосы": "Пылесосы",
    "🤖 Роботы-пылесосы": "Роботы-пылесосы",
    "💨 Фены": "Фены",
    "💇 Стайлеры": "Стайлеры",
    "🌬️ Очистители воздуха": "Очистители воздуха",
    "💧 Сушилки для рук": "Сушилки для рук",
    # Meta categories
    # «Крипта» — категория РАСПОЗНАВАНИЯ (радар/мониторинг понимает такие
    # сообщения), но НЕ товар магазина: в мастер-таблицу её не пускает
    # граница товарности NON_MERCHANDISE_CATEGORIES в parser_module.
    "💰 Крипта": "Крипта",
    "📦 Остальное": "Остальное",
}

ALL_CATEGORIES = list(CATEGORIES.values())


# ===== РЕГИОНЫ =====
REGIONS = {
    "🇪🇺 EU": ["🇪🇺", "европа", "eu ", "евро ", "europe"],
    "🇺🇸 US": ["🇺🇸", "америка", "us ", "usa", "сша", "штаты"],
    "🇭🇰 HK": ["🇭🇰", "гонконг", "hk", "hong kong"],
    "🇨🇳 CN": ["🇨🇳", "китай", "cn ", "china", "кнр"],
    "🇷🇺 RU": ["🇷🇺", "россия", "рст", "ростест", "российский"],
    "🇦🇪 UAE": ["🇦🇪", "оаэ", "дубай", "uae", "dubai", "эмираты"],
    "🇯🇵 JP": ["🇯🇵", "япония", "jp", "japan"],
    "🇰🇷 KR": ["🇰🇷", "корея", "kr", "korea"],
    "🇮🇳 IN": ["🇮🇳", "индия", "india"],
    "🇬🇧 UK": ["🇬🇧", "англия", "uk ", "великобритания"],
    "🇧🇷 BR": ["🇧🇷", "бразилия", "brazil"],
    "🇦🇺 AU": ["🇦🇺", "австралия", "australia"],
    "🇲🇾 MY": ["🇲🇾", "малайзия", "malaysia"],
    "🇮🇩 ID": ["🇮🇩", "индонезия", "indonesia"],
    "🇸🇬 SG": ["🇸🇬", "сингапур", "singapore"],
    "🇵🇾 PY": ["🇵🇾", "парагвай", "paraguay"],
    "🇰🇿 KZ": ["🇰🇿", "казахстан", "kazakhstan"],
    "🇹🇭 TH": ["🇹🇭", "таиланд", "thailand"],
    "🇻🇳 VN": ["🇻🇳", "вьетнам", "vietnam"],
    "🇳🇿 NZ": ["🇳🇿", "новая зеландия", "new zealand"],
    "🇦🇷 AR": ["🇦🇷", "аргентина", "argentina"],
    "🇲🇽 MX": ["🇲🇽", "мексика", "mexico"],
    "🇰🇼 KW": ["🇰🇼", "кувейт", "kuwait"],
    "🇧🇭 BH": ["🇧🇭", "бахрейн", "bahrain"],
    "🇶🇦 QA": ["🇶🇦", "катар", "qatar"],
    "🇴🇲 OM": ["🇴🇲", "оман", "oman"],
    "🇸🇦 SA": ["🇸🇦", "саудовская", "saudi"],
    "🇬🇪 GE": ["🇬🇪", "грузия", "georgia"],
    "🇲🇴 MO": ["🇲🇴", "макао", "macau", "macao"],
    "🌍 GLOBAL": ["🌍", "глобалка", "global", "глобальный"],
}


# ===== ХАРАКТЕРИСТИКИ =====
STORAGE = {
    "64GB": ["64gb", "64гб", "64 gb", "64 гб", "/64", " 64 ", " 64:"],
    "128GB": ["128gb", "128гб", "128 gb", "128 гб", "/128", " 128 ", " 128:"],
    "256GB": ["256gb", "256гб", "256 gb", "256 гб", "/256", " 256 ", " 256:"],
    "512GB": ["512gb", "512гб", "512 gb", "512 гб", "/512", " 512 ", " 512:"],
    "1TB": ["1tb", "1тб", "1 tb", "1 тб", "/1tb", "/1тб", "1024gb", " 1tb:", "1tb:"],
    "2TB": ["2tb", "2тб", "2 tb", "2 тб", "/2tb"],
}

COLORS = {
    "Black": ["чёрный", "черный", "black", "blk", "космос",
              "space black", "матовый черный", "matblack", "graphite", "графит"],
    "Midnight": ["midnight", "полночный"],
    "White": ["белый", "white", "wht"],
    "Starlight": ["starlight", "звёздный"],
    "Blue": ["синий", "голубой", "blue", "ultramarine", "тихоокеанский",
             "prussian blue", "navy", "silverblue", "iceblue", "vinca blue",
             "sky blue", "blueshadow"],
    "Desert": ["desert titanium", "desert"],
    "Gold": ["золотой", "золото", "gold", "pink gold"],
    "Rose Gold": ["rose gold", "розовое золото"],
    "Silver": ["серебро", "серебристый", "silver", "silvershadow"],
    "Pink": ["розовый", "pink", "ceramic pink"],
    "Teal": ["teal"],
    "Sage": ["sage"],
    "Green": ["зелёный", "зеленый", "green", "mint", "мятный"],
    "Red": ["красный", "red", "product red", "coralred"],
    "Purple": ["фиолетовый", "purple", "violet", "лавандовый"],
    "Orange": ["оранжевый", "orange"],
    "Yellow": ["жёлтый", "желтый", "yellow"],
    "Grey": ["серый", "grey", "gray"],
    "Obsidian": ["obsidian", "obisdian", "обсидиан"],
    "Frost": ["frost", "морозный"],
    "Pistachio": ["pistachio", "фисташковый"],
    "Hibiscus": ["hibiscus", "гибискус"],
    "Olive": ["olive", "оливковый"],
    "Fog": ["fog", "туман"],
    "Canyon": ["canyon", "каньон"],
    "Night Sky": ["night sky"],
    "Star White": ["star white"],
    "Burgundy": ["burgundy", "бургунди", "бордовый"],
    "Glacier": ["glacier", "ледниковый"],
    "Slate": ["slate"],
    "Natural": ["натуральный", "natural"],
    "Nickel/Copper": ["nickel/copper", "nickel copper", "никель/коппер"],
    "Copper": ["медный", "copper"],
    "Nickel": ["nickel", "никель"],
    "Ceramic Cinnabar": ["ceramic cinnabar"],
    "Ceramic Pop": ["ceramic pop"],
    "Titanium Natural": ["натуральный титан", "natural titanium", "нат титан"],
    "Titanium Black": ["чёрный титан", "black titanium", "titanium black", "чр титан"],
    "Titanium Blue": ["titanium blue", "голубой титан", "синий титан"],
    "Titanium White": ["белый титан", "white titanium", "бел титан"],
    "Titanium Desert": ["песочный титан"],
}

CONNECTIVITY = {
    "eSIM": ["esim", "есим", "e-sim", "e sim"],
    "1 SIM": ["1sim", "1 sim", "1сим", "one sim", "(1 sim)"],
    "2 SIM": ["2sim", "2 sim", "2сим", "dual sim", "две сим", "(2 sim)"],
    "SIM + eSIM": ["sim+esim", "sim + esim"],
    "Wi-Fi": ["wifi only", "wi-fi only", "вайфай", "wi-fi"],
    "Wi-Fi+Cellular": ["wifi+cellular", "wifi+cell", "вайфай+сим", "lte", "cellular"],
}

PRICE_PATTERNS = [
    # "-> 55 200" или "→ 55200"
    r'[-–—=]>\s*(\d{1,3}[\s\.]?\d{3})',
    # "- 11500" (дефис + пробел + число)
    r'(?:^|[\s])[-–—]\s+(\d{2,3}[\s\.]?\d{3})\b',
    # "50.000" или "78.000" (число с точкой как разделителем тысяч)
    r'\b(\d{2,3})\.(\d{3})\b',
    # Стандартные: "55 200₽" или "55200 руб"
    r'(\d{1,3}[\s\.]?\d{3})\s*(?:₽|руб|р\.?|rub)',
    # "55к" или "55 к"
    r'(\d{2,3})\s*(?:к|k|тыс)',
    # "цена: 55000"
    r'(?:цена|price|стоимость)[\s:]*(\d{1,3}[\s\.]?\d{3})',
    # "товар 55000" или "товар 55 000" — число 5-6 цифр в конце строки
    r'\b(\d{2,3}\s?\d{3})\s*$',
    # "$500"
    r'\$\s*(\d+)',
    # "Ps5 Pro: 50.000" — после двоеточия
    r':\s*(\d{1,3}[\s\.]?\d{3})',
]


# Паттерны для "голых" номеров iPhone (без слова iPhone)
_IP = r'18|17|16|15|14|13|12|11'  # все поддерживаемые номера iPhone
IPHONE_NAKED_PATTERNS = [
    rf'\b({_IP})\s*(?:pro\s*max|про\s*макс|pm|пм)\b',
    rf'\b({_IP})\s*(?:pro|про)\b',
    rf'\b({_IP})\s*(?:plus|плюс|\+)\b',
    rf'\b({_IP})\s*(?:mini|мини)\b',
    rf'\b({_IP})\s*(?:air|эир)\b',
    r'\b(16e|17e|18e|se\s*(?:2022|2020)?|se3|se2)\b',  # iPhone 16e/17e, SE
    rf'\b({_IP})\s+\d{{1,4}}\s*(?:gb|гб|tb|тб)',
    rf'\b({_IP})\s+(?:black|white|blue|pink|green|silver|gold|red|orange|purple|yellow|чёрн|черн|бел|син|розов|зелен|серебр|золот|жёлт|желт)',
    rf'\b({_IP})\s+(?:esim|есим|1sim|2sim|1сим|2сим|e-sim|e\s*sim)',
    rf'\b({_IP})\s+\d{{1,4}}\s*(?:sim|сим)\b',
    # "15 128 Black", "14 256 Midnight" — голая память (2-3 цифры) + цвет
    rf'\b({_IP})\s+\d{{2,3}}\s+(?:black|white|blue|pink|green|silver|gold|red|orange|purple|yellow|midnight|starlight|ultramarine|чёрн|черн|бел|син|розов|зелен|серебр|золот)',
]

# Паттерны для "голых" Samsung S (без слова Galaxy/Samsung)
SAMSUNG_NAKED_PATTERNS = [
    r'\b(s2[4-9])\s*(ultra|ультра)',
    r'\b(s2[4-9])\s*(fe|фе)',
    r'\b(s2[4-9])\s*(\+|plus|плюс)',
    r'\b(s2[4-9])\s+\d{1,2}/\d{2,4}',
    r'\b(z\s*flip\s*[5-9])',
    r'\b(z\s*fold\s*[5-9])',
]

# Паттерны для "голых" Dyson (без слова dyson)
DYSON_NAKED_PATTERNS = [
    r'\b(v1[0-9]|v[6-9])\s*(?:detect|piston|slim|plus|absolute|pro|fluffy)?\b',  # V15, V16, V8 etc.
    r'\b(gen\s*5\s*detect|gen5detect|gen5\b)',
    r'\b(hs09|hs08|hs05)\b',    # Airwrap models
    r'\b(hd1[0-9]|hd0[0-9])\b', # Supersonic HD15, HD16, HD17
    r'\bairwrap\b',
    r'\bairstrait\b',
    r'\bsupersonic\b',
    r'\b(pencilvac|fluffycone)\b',
    r'\\b(wash|submarine)\\b',
]

# Паттерны для "голых" Garmin (без слова garmin)
GARMIN_NAKED_PATTERNS = [
    r'\bfenix\s*\d+\b',
    r'\bvenu\s*(?:x1|\d+)\b',
    r'\binstinct\s*\d+\b',
    r'\bforerunner\s*\d+\b',
    r'\bepix\s*(?:pro\s*)?\d+\b',
]

# Паттерны для "голых" MacBook (без слова macbook, только "Air 13/15" и т.п.)
MACBOOK_NAKED_PATTERNS = [
    r'\bair\s+1[35]\s+(?:m[2-5]|\(m[2-5]|\d{2}/\d{2,4}|\d{4})',  # "Air 13 M4", "Air 13 (M4", "Air 13 16/256", "Air 13 2025"
    r'\bair\s+1[35]\s*(?:16gb|8gb|16г|8г)',  # "Air 13 16GB"
    r'\bmacbook\s+air\s+1[35]\b',  # "MacBook Air 13" without chip
    r'\bair\s+(?:256|512|1tb|2tb)\s*(?:gb|гб)?\b',  # "Air 256 Gb", "Air 512GB" — MacBook Air by storage
]

# Паттерны для "голых" Apple Watch (без слов "apple watch")
APPLE_WATCH_NAKED_PATTERNS = [
    r'\b(s\d{1,2})\s+(?:4[0-9]|5[0-9])\s*(?:mm|мм)\b',  # "S11 42mm", "S10 46mm" (watch sizes 40-59mm)
    r'\b(s\d{1,2})\s+(?:4[0-9]|5[0-9])\s+(?:aluminum|titanium|space|midnight|starlight|silver|gold|pink)',
    r'\bwatch\s+(?:ultra|series)\s*\d+\b',                # "Watch Ultra 2", "Watch Series 11"
    r'\bwatch\s+se\s*[23]?\b',                             # "Watch SE 2"
]


# ===== SIM-ТИП ПО РЕГИОНУ (iPhone / Samsung) =====

# Страны, где iPhone 14+ = eSIM-only (нет физического слота)
ESIM_ONLY_COUNTRIES = {
    'US', 'CA', 'MX', 'JP', 'AE', 'SA', 'BH', 'KW', 'QA', 'OM',
    'GU', 'PR', 'VI',  # US territories
}

# Континентальный Китай: все стандартные iPhone = 2 SIM (нет eSIM)
# Исключения: iPhone Air = eSIM, iPhone 16e/17e = SIM + eSIM, SE = SIM + eSIM
DUAL_NANOSIM_COUNTRIES = {'CN'}

# Гонконг + Макао: iPhone 14-16 = 2 SIM, iPhone 17 = SIM + eSIM (новое!)
# iPhone 13 mini, 12 mini, XS, SE, Air, e-модели — исключения (SIM + eSIM или eSIM)
HK_MO_COUNTRIES = {'HK', 'MO'}


def get_iphone_sim_type(model: str, region: str) -> str:
    """Determine SIM type for iPhone based on model and region.
    Returns: 'eSIM', 'SIM + eSIM', '2 SIM', or '' if unknown.
    """
    if not region or not model:
        return ''

    region = region.upper()
    model_lower = model.lower()

    # === Special models (same everywhere) ===
    # iPhone Duo и Air = eSIM-only во всех странах.
    if 'duo' in model_lower:
        return 'eSIM'
    if 'air' in model_lower:
        return 'eSIM'

    # iPhone SE (2nd/3rd gen) = SIM + eSIM everywhere
    if model_lower.startswith('se') or model_lower == 'se':
        return 'SIM + eSIM'

    # iPhone 16e / 17e = SIM + eSIM everywhere (including China)
    if '16e' in model_lower or '17e' in model_lower:
        return 'SIM + eSIM'

    # === eSIM-only countries (iPhone 14+) ===
    if region in ESIM_ONLY_COUNTRIES:
        # Only iPhone 14 and newer are eSIM-only in these countries
        for gen in ['14', '15', '16', '17', '18']:
            if gen in model_lower:
                return 'eSIM'
        # iPhone 13 and older still have SIM slot even in US
        for gen in ['13', '12', '11', 'xr', 'xs', 'x ']:
            if gen in model_lower:
                return 'SIM + eSIM'
        return ''

    # === Continental China ===
    if region in DUAL_NANOSIM_COUNTRIES:
        # Standard models = 2 SIM
        for gen in ['18', '17', '16', '15', '14', '13', '12', '11', 'xr', 'xs']:
            if gen in model_lower:
                return '2 SIM'
        return ''

    # === Hong Kong + Macau ===
    if region in HK_MO_COUNTRIES:
        # iPhone 17 (non-e, non-Air) = SIM + eSIM (NEW! changed from 2×nano)
        if any(g in model_lower for g in ('17', '18')) and not any(e in model_lower for e in ('17e', '18e')):
            return 'SIM + eSIM'
        # iPhone 13 mini, 12 mini = SIM + eSIM (exception)
        if 'mini' in model_lower and any(g in model_lower for g in ['13', '12']):
            return 'SIM + eSIM'
        # iPhone XS (not XS Max) = SIM + eSIM
        if 'xs' in model_lower and 'max' not in model_lower:
            return 'SIM + eSIM'
        # All other standard models in HK (14, 15, 16, 13, 12, 11, XR, XS Max) = 2 SIM
        for gen in ['16', '15', '14', '13', '12', '11', 'xr', 'xs max']:
            if gen in model_lower:
                return '2 SIM'
        return ''

    # === All other countries (EU, UK, AU, KR, IN, BR, RU, SG, etc.) ===
    # All iPhone models = SIM + eSIM
    return 'SIM + eSIM'


def get_samsung_sim_type(model: str, region: str) -> str:
    """Determine SIM type for Samsung Galaxy S/Z based on region.
    Returns: 'SIM + eSIM', '2 SIM', or '' if unknown.
    """
    if not region or not model:
        return ''

    region = region.upper()
    model_lower = model.lower()

    # Only apply to Galaxy S-series and Z-series flagships
    is_flagship = any(x in model_lower for x in ['s2', 's3', 'ultra', 'fold', 'flip', 'edge'])
    if not is_flagship:
        return ''  # A-series - don't auto-detect

    # China = 2 SIM (no eSIM)
    if region in DUAL_NANOSIM_COUNTRIES:
        return '2 SIM'

    # All other regions = SIM + eSIM
    return 'SIM + eSIM'


# ===== ПРАВИЛА ВАЛИДАЦИИ — обязательные поля для попадания в базу =====

REQUIRED_FIELDS_BY_CATEGORY = {
    # Поля: 'brand' всегда обязателен (проверяется отдельно)
    # Здесь — дополнительные обязательные поля для кажой категории
    'Телефоны':            ['model', 'storage'],  # iPhone 17 Pro Max 256GB
    'Планшеты':            ['model', 'storage'],  # iPad Pro 13 M5 256GB
    'Часы':                ['model', 'size'],     # Apple Watch Series 11 46mm
    'Наушники':            ['model'],              # AirPods Pro 3
    'Компьютеры':          ['model', 'storage'],  # MacBook Pro 16 M5 Pro 1TB
    'Консоли':             ['model'],              # PlayStation 5 Pro
    'Пылесосы':            ['model'],              # Dyson V16 Piston Animal
    'Роботы-пылесосы':     ['model'],              # Dyson Spot+Scrub AI
    'Фены':                ['model'],              # Dyson HD17
    'Стайлеры':            ['model'],              # Dyson HS09 Coanda 2x
    'Очистители воздуха':  ['model'],              # Dyson PH05
    'Сушилки для рук':     ['model'],              # Dyson HU02
    'Фототехника':         ['model'],              # Canon PowerShot G7X Mark III
    'Камеры':              ['model'],              # GoPro Hero 13
    'Дроны':               ['model'],              # DJI Mini 5 Pro
    'Умный дом':           ['model'],              # Яндекс Станция Макс
    'Телевизоры':          ['model'],              # LG OLED55C5RLA
    'Портативные колонки': ['model'],              # JBL Flip 6
    'Саундбары':           ['model'],

    'Видеокарты':          [],
    'Процессоры':          [],
    'Климатическая техника':[],
    'Водонагреватели':     [],
    'Обогреватели':        [],
    'Кофемашины':          [],
    'Акустика':            [],
              # Samsung HW-B650F
    'Аксессуары':          [],                     # бренд + продукт достаточно
    'Бытовая техника':     ['model'],              # Xiaomi Air Fryer 6.5L
}