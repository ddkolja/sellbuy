import Foundation

/// Второй язык без возни с каталогами строк: берём язык системы и подменяем текст.
/// Названия товаров не переводятся — они и так латиницей.
enum Strings {
    static let english: Bool = {
        let code = Locale.preferredLanguages.first ?? "ru"
        return !code.lowercased().hasPrefix("ru")
    }()

    static let table: [String: String] = [
        "Каталог": "Catalogue",
        "Корзина": "Cart",
        "Корзина пуста": "Your cart is empty",
        "Фильтры": "Filters",
        "Сбросить": "Clear",
        "Раздел": "Category",
        "Бренд": "Brand",
        "Память": "Storage",
        "Цвет": "Colour",
        "Связь": "Connectivity",
        "Только в наличии": "In stock only",
        "В наличии": "In stock",
        "Нет в наличии": "Out of stock",
        "нет в наличии": "out of stock",
        "Цена по запросу": "Price on request",
        "Цена уточняется": "Price on request",
        "В корзину": "Add to cart",
        "Недоступно": "Unavailable",
        "Итого": "Total",
        "Убрать": "Remove",
        "Имя": "Your name",
        "Телефон": "Phone number",
        "Комментарий": "Comment",
        "Telegram (если удобно)": "Telegram (optional)",
        "Как с вами связаться": "How to reach you",
        "Отправить заявку": "Place order",
        "Готово": "Done",
        "Закрыть": "Close",
        "Загружаем каталог…": "Loading the catalogue…",
        "Не удалось загрузить": "Could not load",
        "Не удалось отправить заявку": "Could not send the order",
        "Ничего не нашлось": "Nothing found",
        "Добавьте товары из каталога.": "Add items from the catalogue.",
        "Измените запрос или сбросьте фильтры.": "Change the query or clear the filters.",
        "Попробуйте выключить «Только в наличии» в фильтрах.":
            "Try switching off “In stock only” in the filters.",
        "Каталог временно недоступен. Потяните вниз, чтобы повторить.":
            "The catalogue is temporarily unavailable. Pull down to retry.",
        "В наличии — то, по чему сегодня есть цена от поставщика.":
            "In stock means a supplier price is available today.",
        "Возвращайтесь завтра.": "Please come back tomorrow.",
        "Цены предварительные — менеджер подтвердит наличие.":
            "Prices are provisional — a manager confirms availability.",
        "Оплата наличными при получении. Цены предварительные — менеджер подтвердит наличие и итог до того, как вы приедете.":
            "Cash on collection. Prices are provisional — a manager confirms availability and the final total before you come.",
        "Менеджер свяжется с вами по указанному телефону и подтвердит наличие и итоговую цену.":
            "A manager will call you on the number you left and confirm availability and the final price.",
        "Эти позиции сейчас не в наличии — уберите их, чтобы отправить заявку.":
            "These items are out of stock — remove them to place the order.",
        "Самовывоз, оплата наличными": "Collection, cash payment",
    ]

    static func text(_ russian: String) -> String {
        english ? (table[russian] ?? russian) : russian
    }
}

/// Коротко, чтобы не загромождать вёрстку.
func L(_ russian: String) -> String { Strings.text(russian) }

func pieces(_ n: Int) -> String {
    Strings.english ? "\(n) pcs" : "\(n) шт."
}

func goods(_ n: Int) -> String {
    Strings.english ? "\(n) " + (n == 1 ? "item" : "items")
                    : "\(n) " + plural(n, "товар", "товара", "товаров")
}

func modelsWord(_ n: Int) -> String {
    Strings.english ? "\(n) " + (n == 1 ? "model" : "models")
                    : "\(n) " + plural(n, "модель", "модели", "моделей")
}
