import SwiftUI

struct CatalogScreen: View {
    @Environment(Store.self) private var store
    @Environment(\.horizontalSizeClass) private var sizeClass
    @State private var sheet: Sheet?

    private enum Sheet: String, Identifiable {
        case filters, cart
        var id: String { rawValue }
    }

    private var columns: [GridItem] {
        [GridItem(.adaptive(minimum: sizeClass == .regular ? 200 : 158), spacing: 12)]
    }

    var body: some View {
        @Bindable var store = store
        NavigationStack {
            Group {
                if store.isLoading {
                    ProgressView(L("Загружаем каталог…"))
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                } else if let error = store.loadError, store.items.isEmpty {
                    ContentUnavailableView(L("Не удалось загрузить"), systemImage: "wifi.exclamationmark",
                                           description: Text(error))
                } else if store.query.isEmpty && store.selected.isEmpty {
                    SectionsScreen()
                } else {
                    content
                }
            }
            .navigationTitle(L("Каталог"))
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: Route.self) { route in
                switch route {
                case .models(let section): ModelsScreen(section: section)
                case .items(let section, let model): ItemsScreen(section: section, model: model)
                }
            }
            .searchable(text: $store.query, prompt: "iPhone 17 Pro, AirPods…")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { sheet = .filters } label: {
                        Label(L("Фильтры"), systemImage: store.selected.isEmpty
                              ? "line.3.horizontal.decrease.circle"
                              : "line.3.horizontal.decrease.circle.fill")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { sheet = .cart } label: {
                        if store.cartCount > 0 {
                            Label(L("Корзина") + " (\(store.cartCount))", systemImage: "bag.fill")
                        } else {
                            Label(L("Корзина"), systemImage: "bag")
                        }
                    }
                }
            }
            .sheet(item: $sheet) { which in
                switch which {
                case .filters: FiltersScreen()
                case .cart: CartScreen()
                }
            }
        }
        .task { await store.load() }
    }

    private var content: some View {
        ScrollView {
            WindowBanner(window: store.window)
                .padding(.horizontal, 16).padding(.top, 8)

            if store.visible.isEmpty {
                ContentUnavailableView {
                    Label(L("Ничего не нашлось"), systemImage: "magnifyingglass")
                } description: {
                    Text(store.onlyInStock && store.window.open
                         ? L("Попробуйте выключить «Только в наличии» в фильтрах.")
                         : L("Измените запрос или сбросьте фильтры."))
                }
                .padding(.top, 40)
            } else {
                HStack {
                    Text(countLabel).font(.footnote).foregroundStyle(.secondary)
                    Spacer()
                }
                .padding(.horizontal, 16).padding(.top, 10)

                LazyVGrid(columns: columns, spacing: 12) {
                    ForEach(store.visible.prefix(150)) { item in
                        ProductCard(item: item)
                    }
                }
                .padding(.horizontal, 16).padding(.top, 10).padding(.bottom, 24)
            }
        }
        .refreshable { await store.refreshPrices() }
    }

    private var countLabel: String {
        let total = store.visible.count
        let word = plural(total, "товар", "товара", "товаров")
        return total > 150 ? "\(total) \(word) · показаны первые 150" : "\(total) \(word)"
    }
}

func plural(_ n: Int, _ one: String, _ few: String, _ many: String) -> String {
    let a = abs(n) % 100, b = a % 10
    if a > 10 && a < 20 { return many }
    if b > 1 && b < 5 { return few }
    return b == 1 ? one : many
}

func money(_ value: Int) -> String {
    let formatter = NumberFormatter()
    formatter.numberStyle = .decimal
    formatter.groupingSeparator = " "
    return (formatter.string(from: NSNumber(value: value)) ?? "\(value)") + " ₽"
}

struct WindowBanner: View {
    let window: ShopWindow

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: window.open ? "checkmark.circle.fill" : "clock.fill")
                .foregroundStyle(window.open ? .green : .orange)
            Text(text).font(.footnote).foregroundStyle(.secondary)
            Spacer(minLength: 0)
        }
        .padding(12)
        .background((window.open ? Color.green : Color.orange).opacity(0.1),
                    in: RoundedRectangle(cornerRadius: 12))
    }

    private var text: String {
        window.open
        ? L("Цены предварительные — менеджер подтвердит наличие.")
        : (window.message ?? L("Возвращайтесь завтра."))
    }
}

struct ProductCard: View {
    @Environment(Store.self) private var store
    let item: Item

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            photo
            VStack(alignment: .leading, spacing: 6) {
                Text(item.name)
                    .font(.subheadline.weight(.medium))
                    .lineLimit(3)
                    .fixedSize(horizontal: false, vertical: true)
                Text(item.attributes.summary.isEmpty ? item.brand
                     : "\(item.brand) · \(item.attributes.summary)")
                    .font(.caption).foregroundStyle(.secondary).lineLimit(2)
                Spacer(minLength: 4)
                status
            }
            .padding(12)
        }
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 14))
        .overlay(RoundedRectangle(cornerRadius: 14).strokeBorder(.separator.opacity(0.5))
            .allowsHitTesting(false))   // рамка не должна перехватывать нажатие кнопки
    }

    private var photo: some View {
        ZStack {
            Rectangle().fill(.quaternary.opacity(0.4))
            if let url = item.photo {
                AsyncImage(url: url) { image in
                    image.resizable().scaledToFit().padding(10)
                } placeholder: {
                    ProgressView()
                }
            } else {
                Text(item.model)
                    .font(.caption).foregroundStyle(.tertiary)
                    .multilineTextAlignment(.center).padding(8)
            }
        }
        .aspectRatio(1, contentMode: .fit)
        .clipped()
    }

    @ViewBuilder private var status: some View {
        if !store.window.open {
            Text(L("Цена по запросу")).font(.footnote).foregroundStyle(.secondary)
        } else if let price = store.price(for: item) {
            Text(L("В наличии")).font(.caption.weight(.medium)).foregroundStyle(.green)
            Text(money(price)).font(.headline)
            Button {
                store.add(item)
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
            } label: {
                Text(L("В корзину")).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent).controlSize(.small)
        } else {
            Text(L("Нет в наличии")).font(.caption).foregroundStyle(.secondary)
            Text(L("Цена уточняется")).font(.footnote).foregroundStyle(.secondary)
            Button(L("Недоступно")) {}.buttonStyle(.bordered).disabled(true).controlSize(.small)
        }
    }
}
