import SwiftUI

/// Каталог тремя уровнями: разделы → модели → комплектации.
/// Тысяча карточек подряд не каталог, а свалка: человек приходит за моделью.
struct SectionsScreen: View {
    @Environment(Store.self) private var store

    private var columns: [GridItem] { [GridItem(.adaptive(minimum: 158), spacing: 12)] }

    var body: some View {
        ScrollView {
            WindowBanner(window: store.window)
                .padding(.horizontal, 16).padding(.top, 8)
            LazyVGrid(columns: columns, spacing: 12) {
                ForEach(store.sections, id: \.self) { section in
                    NavigationLink(value: Route.models(section)) {
                        SectionTile(section: section,
                                    models: store.models(in: section).count,
                                    photo: store.cover(section: section))
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 16).padding(.vertical, 12)
        }
    }
}

struct ModelsScreen: View {
    @Environment(Store.self) private var store
    let section: String

    private var columns: [GridItem] { [GridItem(.adaptive(minimum: 158), spacing: 12)] }

    var body: some View {
        ScrollView {
            LazyVGrid(columns: columns, spacing: 12) {
                ForEach(store.models(in: section), id: \.self) { model in
                    NavigationLink(value: Route.items(section, model)) {
                        ModelCard(model: model, items: store.items(in: section, model: model))
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(16)
        }
        .navigationTitle(section)
        .navigationBarTitleDisplayMode(.large)
    }
}

struct ItemsScreen: View {
    @Environment(Store.self) private var store
    let section: String
    let model: String

    private var columns: [GridItem] { [GridItem(.adaptive(minimum: 158), spacing: 12)] }

    var body: some View {
        ScrollView {
            LazyVGrid(columns: columns, spacing: 12) {
                ForEach(store.items(in: section, model: model)) { item in
                    ProductCard(item: item)
                }
            }
            .padding(16)
        }
        .navigationTitle(model)
        .navigationBarTitleDisplayMode(.large)
    }
}

struct SectionTile: View {
    let section: String
    let models: Int
    let photo: URL?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ZStack {
                Rectangle().fill(.quaternary.opacity(0.4))
                if let photo {
                    AsyncImage(url: photo) { image in
                        image.resizable().scaledToFit().padding(12)
                    } placeholder: { ProgressView() }
                }
            }
            .aspectRatio(1, contentMode: .fit)
            VStack(alignment: .leading, spacing: 3) {
                Text(section).font(.subheadline.weight(.semibold))
                Text("\(models) \(plural(models, "модель", "модели", "моделей"))")
                    .font(.caption).foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
        }
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 14))
    }
}

struct ModelCard: View {
    @Environment(Store.self) private var store
    let model: String
    let items: [Item]

    private var lowest: Int? { items.compactMap { store.price(for: $0) }.min() }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ZStack {
                Rectangle().fill(.quaternary.opacity(0.4))
                if let photo = items.first(where: { $0.photo != nil })?.photo {
                    AsyncImage(url: photo) { image in
                        image.resizable().scaledToFit().padding(10)
                    } placeholder: { ProgressView() }
                } else {
                    Text(model).font(.caption).foregroundStyle(.tertiary).padding(8)
                }
            }
            .aspectRatio(1, contentMode: .fit)
            VStack(alignment: .leading, spacing: 4) {
                Text(model).font(.subheadline.weight(.medium)).lineLimit(2)
                Text("\(items.first?.brand ?? "") · \(items.count)")
                    .font(.caption).foregroundStyle(.secondary)
                if let lowest {
                    Text((Strings.english ? "from " : "от ") + money(lowest)).font(.headline)
                } else {
                    Text(L("Цена по запросу")).font(.footnote).foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
        }
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 14))
    }
}

enum Route: Hashable {
    case models(String)
    case items(String, String)
}
