import SwiftUI

enum PanelRoute: String, CaseIterable, Identifiable, Hashable {
    case overview, radar, prices, analytics, catalog, monitoring, pricelists, autopost, requests, priceRequests, autoreply, templates, addChat

    var id: String { rawValue }

    var title: String {
        switch self {
        case .overview: "Обзор"
        case .radar: "Радар"
        case .prices: "Наши цены"
        case .analytics: "Аналитика"
        case .catalog: "Каталог"
        case .monitoring: "Мониторинг"
        case .pricelists: "Мои прайсы"
        case .autopost: "Автопостинг"
        case .requests: "Запросы"
        case .priceRequests: "Запросы цен"
        case .autoreply: "Автоответчик"
        case .templates: "Шаблоны"
        case .addChat: "Добавить чат"
        }
    }

    var symbol: String {
        switch self {
        case .overview: "house"
        case .radar: "scope"
        case .prices: "tag"
        case .analytics: "chart.bar"
        case .catalog: "square.grid.2x2"
        case .monitoring: "waveform.path.ecg"
        case .pricelists: "list.bullet.rectangle"
        case .autopost: "paperplane"
        case .requests: "tray"
        case .priceRequests: "tray.full"
        case .autoreply: "bubble.left.and.bubble.right"
        case .templates: "text.bubble"
        case .addChat: "plus.bubble"
        }
    }

    var path: String {
        switch self {
        case .overview: "index.html"
        case .radar: "radar.html"
        case .prices: "parser.html#final"
        case .analytics: "analytics.html"
        case .catalog: "catalog.html"
        case .monitoring: "monitor.html"
        case .pricelists: "pricelist.html"
        case .autopost: "autopost.html"
        case .requests: "requests.html"
        case .priceRequests: "price_requests.html"
        case .autoreply: "autoreply.html"
        case .templates: "templates.html"
        case .addChat: "add_chat.html"
        }
    }

    var url: URL { URL(string: "https://sellbuybot.dieza.net/" + path)! }
}

struct RootView: View {
    @State private var selection: PanelRoute = .prices

    var body: some View {
        TabView(selection: $selection) {
            panel(.overview)
                .tabItem { Label("Обзор", systemImage: PanelRoute.overview.symbol) }
                .tag(PanelRoute.overview)
            panel(.radar)
                .tabItem { Label("Радар", systemImage: PanelRoute.radar.symbol) }
                .tag(PanelRoute.radar)
            panel(.prices)
                .tabItem { Label("Цены", systemImage: PanelRoute.prices.symbol) }
                .tag(PanelRoute.prices)
            panel(.analytics)
                .tabItem { Label("Аналитика", systemImage: PanelRoute.analytics.symbol) }
                .tag(PanelRoute.analytics)
            more
                .tabItem { Label("Ещё", systemImage: "ellipsis.circle") }
                .tag(PanelRoute.catalog)
        }
    }

    private func panel(_ route: PanelRoute) -> some View {
        NavigationStack {
            PanelPage(route: route)
                .navigationTitle(route.title)
                .navigationBarTitleDisplayMode(.inline)
        }
    }

    private var more: some View {
        NavigationStack {
            List {
                Section("Торговля") {
                    routeLink(.catalog)
                    routeLink(.monitoring)
                    routeLink(.pricelists)
                    routeLink(.priceRequests)
                    routeLink(.autopost)
                }
                Section("Инструменты") {
                    routeLink(.requests)
                    routeLink(.autoreply)
                    routeLink(.templates)
                    routeLink(.addChat)
                }
            }
            .navigationTitle("Ещё")
            .navigationDestination(for: PanelRoute.self) { route in
                PanelPage(route: route)
                    .navigationTitle(route.title)
                    .navigationBarTitleDisplayMode(.inline)
            }
        }
    }

    private func routeLink(_ route: PanelRoute) -> some View {
        NavigationLink(value: route) {
            Label(route.title, systemImage: route.symbol)
                .padding(.vertical, 4)
        }
    }
}
