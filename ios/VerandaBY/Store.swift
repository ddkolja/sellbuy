import Foundation
import Observation

/// Состояние витрины. Каталог кэшируется, цены — никогда:
/// они существуют только внутри рабочих часов магазина.
@MainActor
@Observable
final class Store {
    static let base = URL(string: "https://verandaby.shop/api/v1")!

    private(set) var items: [Item] = []
    private(set) var prices: [String: Int] = [:]
    private(set) var window: ShopWindow = .unknown
    private(set) var isLoading = true
    private(set) var loadError: String?

    var query = ""
    var onlyInStock = true
    var selected: [Facet: String] = [:]
    var cart: [String: Int] = [:] {
        didSet { saveCart() }
    }

    private let session: URLSession = {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 20
        config.waitsForConnectivity = true
        return URLSession(configuration: config)
    }()

    init() { cart = Self.loadCart() }

    // MARK: - Загрузка

    func load() async {
        isLoading = items.isEmpty
        loadError = nil
        do {
            if items.isEmpty {
                let catalog: CatalogResponse = try await get("catalog")
                items = catalog.sections.flatMap { section in
                    section.brands.flatMap { brand in
                        brand.positions.flatMap { position in
                            position.variants.map {
                                Item(variant: $0, section: section.name,
                                     brand: brand.name, model: position.model)
                            }
                        }
                    }
                }
                window = catalog.window
            }
            await refreshPrices()
        } catch {
            loadError = L("Каталог временно недоступен. Потяните вниз, чтобы повторить.")
        }
        isLoading = false
    }

    /// Цены живут минуты, поэтому обновляются отдельно от каталога.
    func refreshPrices() async {
        do {
            let response: PricesResponse = try await get("prices")
            prices = response.prices ?? [:]
            window = response.window
        } catch ShopError.closed {
            prices = [:]
            window = ShopWindow(open: false, openAt: window.openAt,
                                closeAt: window.closeAt, message: window.message)
        } catch {
            // Молча оставляем прошлые цены: сеть могла моргнуть.
        }
    }

    private func get<T: Decodable>(_ path: String) async throws -> T {
        let (data, response) = try await session.data(from: Self.base.appending(path: path))
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if code == 403, let closed = try? JSONDecoder().decode(PricesResponse.self, from: data) {
            window = closed.window
            throw ShopError.closed(closed.message ?? L("Возвращайтесь завтра."))
        }
        guard code == 200 else { throw ShopError.server("Сервер ответил \(code)") }
        return try JSONDecoder().decode(T.self, from: data)
    }

    // MARK: - Витрина

    func price(for item: Item) -> Int? { prices[item.id] }

    /// Разделы в порядке каталога — по ним и ходят, а не по плоскому списку.
    var sections: [String] {
        var seen = Set<String>()
        return items.compactMap { seen.insert($0.section).inserted ? $0.section : nil }
    }

    func models(in section: String) -> [String] {
        var seen = Set<String>()
        return items.filter { $0.section == section }
            .compactMap { seen.insert($0.model).inserted ? $0.model : nil }
    }

    func items(in section: String, model: String) -> [Item] {
        items.filter { $0.section == section && $0.model == model }
    }

    func cover(section: String) -> URL? {
        items.first { $0.section == section && $0.photo != nil }?.photo
    }
    func inStock(_ item: Item) -> Bool { prices[item.id] != nil }

    /// Товары после поиска и всех выбранных фильтров.
    var visible: [Item] {
        let words = query.lowercased().split(whereSeparator: \.isWhitespace).map(String.init)
        return items.filter { item in
            guard item.matches(words: words) else { return false }
            for (facet, value) in selected where item.value(for: facet) != value { return false }
            if onlyInStock && window.open && !inStock(item) { return false }
            return true
        }
    }

    /// Значения фильтра считаются по уже отфильтрованному набору,
    /// чтобы не предлагать выбор, который ничего не найдёт.
    func options(for facet: Facet) -> [String] {
        let pool = items.filter { item in
            for (other, value) in selected where other != facet && (other == .section || other == .brand) {
                if item.value(for: other) != value { return false }
            }
            return true
        }
        let values = Set(pool.compactMap { $0.value(for: facet) })
        return facet == .storage ? values.sorted(by: Self.byCapacity) : values.sorted()
    }

    private static func byCapacity(_ a: String, _ b: String) -> Bool {
        func bytes(_ s: String) -> Int {
            (Int(s.prefix(while: \.isNumber)) ?? 0) * (s.localizedCaseInsensitiveContains("TB") ? 1024 : 1)
        }
        return bytes(a) < bytes(b)
    }

    func resetFilters() {
        selected.removeAll()
        query = ""
    }

    // MARK: - Корзина

    var cartLines: [CartLine] {
        cart.compactMap { key, quantity in
            items.first { $0.id == key }.map { CartLine(item: $0, quantity: quantity) }
        }
        .sorted { $0.item.name < $1.item.name }
    }

    var cartCount: Int { cart.values.reduce(0, +) }

    var cartTotal: Int {
        cartLines.reduce(0) { $0 + (prices[$1.item.id] ?? 0) * $1.quantity }
    }

    /// Позиции, по которым цена ушла, пока корзина лежала.
    var unavailableLines: [Item] {
        cartLines.filter { prices[$0.item.id] == nil }.map(\.item)
    }

    func add(_ item: Item) { cart[item.id, default: 0] += 1 }

    func setQuantity(_ quantity: Int, for item: Item) {
        if quantity <= 0 { cart[item.id] = nil } else { cart[item.id] = min(quantity, 99) }
    }

    func clearCart() { cart = [:] }

    private static let cartKey = "cart.v1"
    private func saveCart() {
        UserDefaults.standard.set(cart, forKey: Self.cartKey)
    }
    private static func loadCart() -> [String: Int] {
        UserDefaults.standard.dictionary(forKey: cartKey) as? [String: Int] ?? [:]
    }

    // MARK: - Заявка

    func submitOrder(name: String, phone: String, telegram: String,
                     comment: String) async throws -> Int {
        var request = URLRequest(url: Self.base.appending(path: "order"))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: [
            "name": name, "phone": phone, "telegram": telegram, "comment": comment,
            "delivery_method": L("Самовывоз, оплата наличными"),
            "items": cartLines.map { ["key": $0.item.id, "quantity": $0.quantity] },
        ])

        let (data, response) = try await session.data(for: request)
        let decoded = try JSONDecoder().decode(OrderResponse.self, from: data)
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0

        guard code == 200, decoded.ok, let number = decoded.orderID else {
            if decoded.reason == "out_of_stock" { await refreshPrices() }
            throw ShopError.server(decoded.message ?? L("Не удалось отправить заявку"))
        }
        clearCart()
        return number
    }
}
