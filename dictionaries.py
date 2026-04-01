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
                    "12 Pro Max": ["12 pro max", "12пм", "12 про макс"],
                    "12 Pro": ["12 pro", "12 про"],
                    "12 Mini": ["12 mini", "12 мини"],
                    "12": ["iphone 12", "айфон 12"],
                    "11 Pro Max": ["11 pro max", "11 про макс"],
                    "11 Pro": ["11 pro", "11 про"],
                    "11": ["iphone 11", "айфон 11"],
                    "SE": ["iphone se", "айфон se", "айфон се"],
                }
            },
            "iPad": {
                "aliases": ["ipad", "айпад", "айпэд", "ipro", "pad mini", "pad pro", "айпад мини", "айпад про"],
                "category": "Планшеты",
                "models": {
                    "Pro 13 M5": ["pro 13 m5", "про 13 м5", "ipro 13 m5", "ipad pro 13 m5"],
                    "Pro 11 M5": ["pro 11 m5", "про 11 м5", "ipro 11 m5", "ipad pro 11 m5", "ipro 11"],
                    "Pro 13 M4": ["pro 13 m4", "про 13 м4", "ipad pro 13"],
                    "Pro 11 M4": ["pro 11 m4", "про 11 м4", "ipad pro 11 m4", "ipad pro 11"],
                    "Air 13 M3": ["air 13 m3", "ipad air 13", "эир 13 м3"],
                    "Air 11 M3": ["air 11 m3", "ipad air 11", "эир 11 м3"],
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
                    "Pro 16 M5 Max": ["pro 16 m5 max", "про 16 м5 макс"],
                    "Pro 16 M5 Pro": ["pro 16 m5 pro", "про 16 м5 про"],
                    "Pro 16 M5": ["pro 16 m5", "про 16 м5"],
                    "Pro 16 M4 Pro": ["pro 16 m4 pro", "про 16 м4 про"],
                    "Pro 16 M4 Max": ["pro 16 m4 max", "про 16 м4 макс"],
                    "Pro 16 M4": ["pro 16 m4", "про 16 м4"],
                    "Pro 16 M3 Pro": ["pro 16 m3 pro", "про 16 м3 про"],
                    "Pro 16 M3 Max": ["pro 16 m3 max", "про 16 м3 макс"],
                    "Pro 16 M3": ["pro 16 m3", "про 16 м3", "pro 16"],
                    "Pro 16 M1": ["pro 16 m1", "про 16 м1"],
                    "Pro 14 M5 Pro": ["pro 14 m5 pro", "про 14 м5 про"],
                    "Pro 14 M5 Max": ["pro 14 m5 max", "про 14 м5 макс"],
                    "Pro 14 M5": ["pro 14 m5", "про 14 м5"],
                    "Pro 14 M4 Pro": ["pro 14 m4 pro", "про 14 м4 про"],
                    "Pro 14 M4 Max": ["pro 14 m4 max", "про 14 м4 макс"],
                    "Pro 14 M4": ["pro 14 m4", "про 14 м4"],
                    "Pro 14 M3 Pro": ["pro 14 m3 pro", "про 14 м3 про"],
                    "Pro 14 M3 Max": ["pro 14 m3 max", "про 14 м3 макс"],
                    "Pro 14 M3": ["pro 14 m3", "про 14 м3", "pro 14"],
                    "Pro 14 M1": ["pro 14 m1", "про 14 м1"],
                    "Air 15 M4": ["air 15 m4", "air 15 (m4", "macbook air 15 m4", "macbook air 15", "air 15", "эир 15 м4"],
                    "Air 15 M3": ["air 15 m3", "macbook air 15 m3", "air 15 (m3"],
                    "Air 15 M2": ["air 15 m2", "macbook air 15 m2", "air 15 (m2"],
                    "Air 13 M4": ["air 13 m4", "air 13 (m4", "macbook air 13 m4", "macbook air 13", "air 13", "эир 13 м4"],
                    "Air 13 M3": ["air 13 m3", "air 13 (m3", "macbook air 13 m3"],
                    "Air 13 M2": ["air 13 m2", "air 13 (m2", "macbook air 13 m2"],
                    "Air 13 M1": ["air 13 m1", "air 13 (m1", "macbook air 13 m1"],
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
                    "Pro 3": ["airpods pro 3", "air pods pro 3", "про 3"],
                    "Pro 2": ["airpods pro 2", "air pods pro 2", "про 2"],
                    "4 ANC": ["4 anc", "4 анц", "4 шумодав", "4 с шумодавом", "air pods 4 anc", "airpods 4 anc", "шумоподавлен", "шумуоподавлен"],
                    "4": ["airpods 4", "аирподс 4", "без шумодава", "air pods 4"],
                    "Max 2": ["max 2", "макс 2"],
                    "Max": ["airpods max", "аирподс макс"],
                }
            },
            "Apple Watch": {
                "aliases": ["apple watch", "эпл вотч", "часы apple", "iwatch", "watch ultra", "watch series"],
                "category": "Часы",
                "models": {
                    "Ultra 2": ["watch ultra 2", "ultra 2", "ультра 2"],
                    "Ultra": ["watch ultra", "ультра"],
                    "Series 11": ["series 11", "watch 11", "aw11", "s11 ", " s11 ", "series11", "apple watch 11", "s11\t"],
                    "Series 10": ["series 10", "watch 10", "s10 ", " s10 ", "series10", "s10\t"],
                    "SE 3": ["watch se 3", "watch se3", "se3", "watch se (3", "watch se 2025"],
                    "SE 2": ["watch se 2", "watch se2", "se 2", "se2"],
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
                "category": "Остальное",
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
            "Galaxy S": {
                "aliases": ["galaxy s", "галакси с", "галакси s", "samsung s ", " s2", " s24", " s25", " s26"],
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
                }
            },
            "Galaxy A": {
                "aliases": ["galaxy a", "галакси а", "samsung a", "самсунг a"],
                "category": "Телефоны",
                "models": {
                    "A56": ["galaxy a56", "a56", "а56"],
                    "A55": ["galaxy a55", "a55", "а55"],
                    "A36": ["galaxy a36", "a36", "а36"],
                    "A35": ["galaxy a35", "a35", "а35"],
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
                "aliases": ["galaxy watch", "галакси вотч"],
                "category": "Часы",
                "models": {
                    "Ultra 2025": ["watch ultra 2025", "ultra 2025", "sm-l705"],
                    "Ultra": ["galaxy watch ultra", "вотч ультра"],
                    "8": ["watch 8", "вотч 8", "sm-l330"],
                    "7": ["watch 7", "вотч 7"],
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
        "aliases": ["xiaomi", "сяоми", "ксиаоми", "миша", "xiomi", "redmi", "редми", "poco", "поко"],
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
                    "400 Pro": ["400 pro", "400 про"],
                    "400 Lite": ["400 lite", "400 лайт"],
                    "400": ["honor 400", "хонор 400"],
                    "300 Ultra": ["300 ultra", "300 ультра"],
                    "300 Pro": ["300 pro", "300 про"],
                    "300": ["honor 300", "хонор 300"],
                    "200 Pro": ["200 pro", "200 про"],
                    "200 Lite": ["200 lite", "200 лайт"],
                    "200": ["honor 200", "хонор 200"],
                    "Magic 7 Pro": ["magic 7 pro", "мэджик 7 про"],
                    "Magic 7": ["magic 7", "мэджик 7"],
                    "Magic V3": ["magic v3", "мэджик в3"],
                    "Magic V2": ["magic v2", "мэджик в2"],
                }
            },
        }
    },

    "Huawei": {
        "aliases": ["huawei", "хуавей", "хуавэй", "хуавеи"],
        "products": {
            "Huawei": {
                "aliases": ["huawei", "хуавей"],
                "category": "Телефоны",
                "models": {
                    "Pura 80 Ultra": ["pura 80 ultra", "пура 80 ультра"],
                    "Pura 80 Pro": ["pura 80 pro", "пура 80 про"],
                    "Pura 80": ["pura 80", "пура 80"],
                    "Pura 70 Ultra": ["pura 70 ultra", "пура 70 ультра"],
                    "Pura 70 Pro": ["pura 70 pro", "пура 70 про"],
                    "Pura 70": ["pura 70", "пура 70"],
                    "Mate 70 Pro": ["mate 70 pro", "мейт 70 про"],
                    "Mate 70": ["mate 70", "мейт 70"],
                    "Mate X6": ["mate x6", "мейт х6"],
                    "Mate X5": ["mate x5", "мейт х5"],
                    "Nova 13 Pro": ["nova 13 pro", "нова 13 про"],
                    "Nova 13": ["nova 13", "нова 13"],
                }
            },
        }
    },

    "Nothing": {
        "aliases": ["nothing", "нафинг"],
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

    "Google": {
        "aliases": ["google", "гугл", "pixel", "пиксель"],
        "products": {
            "Pixel": {
                "aliases": ["pixel", "пиксель"],
                "category": "Телефоны",
                "models": {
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
                "aliases": ["sony vr2", "vr2", "playstation vr", "ps vr", "psvr", "vr 2"],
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
                "aliases": ["disc drive", "дисковод", "док станция", "charging station", "док-станция"],
                "category": "Аксессуары",
                "models": {
                    "Disc Drive PS5 Pro/Slim": ["disc drive", "дисковод"],
                    "Charging Station": ["док станция", "charging station", "зарядная"],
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
        "aliases": ["nintendo", "нинтендо"],
        "products": {
            "Switch": {
                "aliases": ["switch", "свитч", "свич"],
                "category": "Консоли",
                "models": {
                    "2": ["switch 2", "свитч 2"],
                    "OLED": ["oled", "олед"],
                    "Lite": ["lite", "лайт"],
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

    "DJI": {
        "aliases": ["dji", "дджи", "джи", "дджиай"],
        "products": {
            "Mavic": {
                "aliases": ["mavic", "мавик"],
                "category": "Дроны",
                "models": {
                    "4 Pro": ["mavic 4 pro", "мавик 4 про"],
                    "3 Pro": ["mavic 3 pro", "мавик 3 про"],
                    "3 Classic": ["3 classic", "3 классик"],
                    "Mini 4 Pro": ["mini 4 pro", "мини 4 про"],
                    "Mini 3 Pro": ["mini 3 pro", "мини 3 про"],
                }
            },
            "Osmo": {
                "aliases": ["osmo", "осмо"],
                "category": "Камеры",
                "models": {
                    "Pocket 3": ["pocket 3", "покет 3"],
                    "Action 5 Pro": ["action 5 pro", "экшн 5 про"],
                    "Action 4": ["action 4", "экшн 4"],
                }
            },
        }
    },

    "Logitech": {
        "aliases": ["logitech", "логитек", "логитех"],
        "products": {
            "Logitech": {
                "aliases": ["logitech", "логитек"],
                "category": "Периферия",
                "models": {}
            },
        }
    },

    "Anker": {
        "aliases": ["anker", "анкер", "soundcore"],
        "products": {
            "Soundcore": {
                "aliases": ["soundcore", "саундкор"],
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
            "Акустика": {
                "aliases": ["partybox", "party light", "boombox", "charge", "flip", "clip", "go", "xtreme", "soundbar", "акустика", "колонка"],
                "category": "Акустика",
                "models": {
                    "Partybox": ["partybox", "патибокс"],
                    "Boombox": ["boombox", "бумбокс"],
                    "Charge": ["charge", "чардж"],
                    "Flip": ["flip", "флип"],
                    "Clip": ["clip", "клип"],
                    "Go": ["go 3", "go 4", "гоу", "го 3", "го 4"],
                    "Xtreme": ["xtreme", "экстрим"],
                    "Soundbar": ["soundbar", "саундбар"]
                }
            },
            "Наушники": {
                "aliases": ["наушники", "tws", "quantum"],
                "category": "Наушники",
                "models": {
                    "Tour Pro": ["tour pro", "тур про"],
                    "Tour One": ["tour one", "тур ван"],
                    "Tune Beam": ["tune beam", "тюн бим"],
                    "Live Pro": ["live pro", "лайв про"],
                }
            },
            "Микрофоны": {
                "aliases": ["микрофоны", "микрофон", "microphone", "pm100"],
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

    "Garmin": {
        "aliases": ["garmin", "гармин"],
        "products": {
            "Garmin": {
                "aliases": ["garmin", "гармин"],
                "category": "Часы",
                "models": {
                    "Fenix 8": ["fenix 8", "феникс 8"],
                    "Fenix 7": ["fenix 7", "феникс 7"],
                    "Epix 2": ["epix 2", "эпикс 2"],
                    "Venu X1": ["venu x1", "вену х1"],
                    "Venu 3": ["venu 3", "вену 3"],
                    "Venu 2": ["venu 2", "вену 2"],
                    "Forerunner 965": ["forerunner 965", "форераннер 965"],
                    "Forerunner 265": ["forerunner 265", "форераннер 265"],
                    "Instinct 3": ["instinct 3", "инстинкт 3"],
                    "Instinct 2": ["instinct 2", "инстинкт 2"],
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
        "aliases": ["яндекс", "yandex"],
        "products": {
            "Яндекс Станция": {
                "aliases": ["яндекс станция", "станция мини", "станция"],
                "category": "Умный дом",
                "models": {
                    "Макс": ["станция макс"],
                    "Мини 3 Про": ["мини 3 про", "мини 3 про с часами"],
                    "Мини 3": ["мини 3 с часами", "мини 3"],
                    "Мини 2": ["мини 2"],
                    "Лайт": ["станция лайт"],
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

    "GoPro": {
        "aliases": ["gopro", "гопро", "go pro"],
        "products": {
            "GoPro": {
                "aliases": ["gopro", "гопро"],
                "category": "Камеры",
                "models": {
                    "Hero 13 Black": ["hero 13", "хиро 13"],
                    "Hero 12 Black": ["hero 12", "хиро 12"],
                }
            },
        }
    },

    "Bang & Olufsen": {
        "aliases": ["bang & olufsen", "bang&olufsen", "b&o", "beoplay", "beosound", "бэнг олуфсен"],
        "products": {
            "B&O": {
                "aliases": ["beoplay", "beosound", "b&o"],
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
                    "ton", "тонкоин", "bnb", "бнб", "sol", "солана", "solana", "trx", "tron", "трон",
                    "usdc", "юсдс", "not", "нотcoin", "крипт", "crypto", "криптовалют"],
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
                "aliases": ["trx", "tron", "трон", "трх"],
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
_IP = r'17|16|15|14|13|12|11'  # все поддерживаемые номера iPhone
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
    # iPhone Air = eSIM-only everywhere (including China)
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
        for gen in ['14', '15', '16', '17']:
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
        for gen in ['17', '16', '15', '14', '13', '12', '11', 'xr', 'xs']:
            if gen in model_lower:
                return '2 SIM'
        return ''

    # === Hong Kong + Macau ===
    if region in HK_MO_COUNTRIES:
        # iPhone 17 (non-e, non-Air) = SIM + eSIM (NEW! changed from 2×nano)
        if '17' in model_lower and '17e' not in model_lower:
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
    'Саундбары':           ['model'],              # Samsung HW-B650F
    'Аксессуары':          [],                     # бренд + продукт достаточно
    'Бытовая техника':     ['model'],              # Xiaomi Air Fryer 6.5L
}