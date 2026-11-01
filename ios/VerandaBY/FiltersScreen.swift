import SwiftUI

/// Фильтры показываем плитками: видно сразу все значения, без выпадающих списков.
struct FiltersScreen: View {
    @Environment(Store.self) private var store
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                stockSection
                facetSections
            }
            .navigationTitle(L("Фильтры"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { toolbar }
        }
    }

    private var stockSection: some View {
        @Bindable var store = store
        return Section {
            Toggle(L("Только в наличии"), isOn: $store.onlyInStock)
        } footer: {
            Text(L("В наличии — то, по чему сегодня есть цена от поставщика."))
        }
    }

    private var facetSections: some View {
        ForEach(usableFacets) { pair in
            Section(pair.facet.title) {
                ChipRow(options: pair.options,
                        selection: store.selected[pair.facet],
                        tap: { toggle(pair.facet, $0) })
            }
        }
    }

    @ToolbarContentBuilder private var toolbar: some ToolbarContent {
        ToolbarItem(placement: .topBarLeading) {
            Button(L("Сбросить")) { store.resetFilters() }
                .disabled(store.selected.isEmpty && store.query.isEmpty)
        }
        ToolbarItem(placement: .topBarTrailing) {
            Button((Strings.english ? "Show " : "Показать ") + "\(store.visible.count)") { dismiss() }
                .fontWeight(.semibold)
        }
    }

    private struct FacetOptions: Identifiable {
        let facet: Facet
        let options: [String]
        var id: Facet { facet }
    }

    /// Показываем только те фильтры, где есть из чего выбирать.
    private var usableFacets: [FacetOptions] {
        Facet.allCases
            .map { FacetOptions(facet: $0, options: store.options(for: $0)) }
            .filter { $0.options.count > 1 }
    }

    private func toggle(_ facet: Facet, _ value: String) {
        store.selected[facet] = store.selected[facet] == value ? nil : value
    }
}

struct ChipRow: View {
    let options: [String]
    let selection: String?
    let tap: (String) -> Void

    private let columns = [GridItem(.adaptive(minimum: 92), spacing: 8)]

    var body: some View {
        LazyVGrid(columns: columns, alignment: .leading, spacing: 8) {
            ForEach(options, id: \.self) { value in
                Chip(title: value, isOn: selection == value) { tap(value) }
            }
        }
        .padding(.vertical, 2)
    }
}

struct Chip: View {
    let title: String
    let isOn: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.subheadline)
                .lineLimit(1)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 7)
                .background(background, in: RoundedRectangle(cornerRadius: 9))
                .foregroundStyle(isOn ? Color.white : Color.primary)
        }
        .buttonStyle(.plain)
    }

    private var background: AnyShapeStyle {
        isOn ? AnyShapeStyle(.tint) : AnyShapeStyle(.quaternary.opacity(0.5))
    }
}
