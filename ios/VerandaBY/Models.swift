import Foundation

/// Ответы единой точки данных. Правила магазина живут на сервере:
/// приложение их не вычисляет, а показывает то, что сервер разрешил отдать.

struct ShopWindow: Decodable {
    let open: Bool
    let openAt: String
    let closeAt: String
    let message: String?

    enum CodingKeys: String, CodingKey {
        case open
        case openAt = "open_at"
        case closeAt = "close_at"
        case message
    }

    static let unknown = ShopWindow(open: false, openAt: "10:30", closeAt: "19:00", message: nil)
}

struct Attributes: Decodable, Hashable {
    let storage: String?
    let ram: String?
    let color: String?
    let sim: String?
    let connectivity: String?

    /// Короткая строка под названием: «256GB · Blue · SIM + eSIM».
    var summary: String {
        [storage, color, sim, connectivity].compactMap { $0 }.joined(separator: " · ")
    }
}

struct Variant: Decodable {
    let key: String
    let slug: String
    let name: String
    let attributes: Attributes
    let photo: String?
}

struct Position: Decodable {
    let model: String
    let slug: String
    let variants: [Variant]
}

struct Brand: Decodable {
    let name: String
    let slug: String
    let positions: [Position]
}

struct CatalogSection: Decodable {
    let name: String
    let slug: String
    let brands: [Brand]
}

struct CatalogResponse: Decodable {
    let ok: Bool
    let window: ShopWindow
    let positions: Int
    let variants: Int
    let sections: [CatalogSection]
}

struct PricesResponse: Decodable {
    let ok: Bool
    let window: ShopWindow
    let prices: [String: Int]?
    let message: String?
}

struct OrderResponse: Decodable {
    let ok: Bool
    let orderID: Int?
    let total: Int?
    let message: String?
    let reason: String?
    let items: [String]?

    enum CodingKeys: String, CodingKey {
        case ok
        case orderID = "order_id"
        case total, message, reason, items
    }
}

/// Плоская позиция витрины: вариант вместе с его разделом, брендом и моделью.
struct Item: Identifiable, Hashable {
    let id: String          // ключ варианта, он же опознаватель в корзине и заявке
    let section: String
    let brand: String
    let model: String
    let name: String
    let attributes: Attributes
    let photo: URL?

    private let haystack: String

    init(variant: Variant, section: String, brand: String, model: String) {
        self.id = variant.key
        self.section = section
        self.brand = brand
        self.model = model
        self.name = variant.name
        self.attributes = variant.attributes
        self.photo = variant.photo.flatMap(URL.init(string:))
        self.haystack = "\(variant.name) \(brand) \(model)".lowercased()
    }

    /// Запрос «Pitaka iPhone 18 Pro» — это три слова, а не одна строка:
    /// ищем каждое по отдельности, порядок и лишние пробелы роли не играют.
    func matches(words: [String]) -> Bool {
        words.allSatisfy { haystack.contains($0) }
    }

    func value(for facet: Facet) -> String? {
        switch facet {
        case .section: return section
        case .brand: return brand
        case .storage: return attributes.storage
        case .color: return attributes.color
        case .sim: return attributes.sim
        case .connectivity: return attributes.connectivity
        }
    }
}

enum Facet: String, CaseIterable, Identifiable {
    case section, brand, storage, color, sim, connectivity
    var id: String { rawValue }

    var title: String {
        switch self {
        case .section: return L("Раздел")
        case .brand: return L("Бренд")
        case .storage: return L("Память")
        case .color: return L("Цвет")
        case .sim: return "SIM"
        case .connectivity: return L("Связь")
        }
    }
}

enum ShopError: LocalizedError {
    case closed(String)
    case server(String)

    var errorDescription: String? {
        switch self {
        case .closed(let text), .server(let text): return text
        }
    }
}

/// Строка корзины. Отдельный тип, а не кортеж: по нему строится список в SwiftUI.
struct CartLine: Identifiable, Hashable {
    let item: Item
    let quantity: Int
    var id: String { item.id }
}
