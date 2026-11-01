import SwiftUI

struct CartScreen: View {
    @Environment(Store.self) private var store
    @Environment(\.dismiss) private var dismiss

    @State private var name = ""
    @State private var phone = ""
    @State private var telegram = ""
    @State private var comment = ""
    @State private var sending = false
    @State private var failure: String?
    @State private var placedNumber: Int?

    var body: some View {
        NavigationStack {
            Group {
                if let number = placedNumber {
                    placed(number)
                } else if store.cartLines.isEmpty {
                    ContentUnavailableView(L("Корзина пуста"), systemImage: "bag",
                                           description: Text(L("Добавьте товары из каталога.")))
                } else {
                    form
                }
            }
            .navigationTitle(L("Корзина"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button(L("Закрыть")) { dismiss() }
                }
            }
        }
    }

    private var form: some View {
        Form {
            Section {
                ForEach(store.cartLines) { line in
                    CartLineRow(item: line.item, quantity: line.quantity)
                }
            }

            if !store.unavailableLines.isEmpty {
                Section {
                    ForEach(store.unavailableLines) { item in
                        Label(item.name, systemImage: "exclamationmark.triangle")
                            .font(.footnote).foregroundStyle(.orange)
                    }
                } footer: {
                    Text(L("Эти позиции сейчас не в наличии — уберите их, чтобы отправить заявку."))
                }
            }

            Section {
                LabeledContent(L("Итого")) {
                    Text(money(store.cartTotal)).font(.headline)
                }
            }

            Section(L("Как с вами связаться")) {
                TextField(L("Имя"), text: $name).textContentType(.name)
                TextField(L("Телефон"), text: $phone)
                    .textContentType(.telephoneNumber).keyboardType(.phonePad)
                TextField(L("Telegram (если удобно)"), text: $telegram)
                    .textInputAutocapitalization(.never)
                TextField(L("Комментарий"), text: $comment, axis: .vertical).lineLimit(1...4)
            }

            if let failure {
                Section { Text(failure).font(.footnote).foregroundStyle(.red) }
            }

            Section {
                Button(action: send) {
                    HStack {
                        Spacer()
                        if sending { ProgressView().padding(.trailing, 6) }
                        Text(L("Отправить заявку"))
                            .fontWeight(.semibold)
                        Spacer()
                    }
                }
                .disabled(!canSend)
            } footer: {
                Text(L("Оплата наличными при получении. Цены предварительные — менеджер подтвердит наличие и итог до того, как вы приедете."))
            }
        }
    }

    private var canSend: Bool {
        store.window.open && !sending
        && store.unavailableLines.isEmpty
        && phone.trimmingCharacters(in: .whitespaces).count >= 6
    }

    private func send() {
        sending = true
        failure = nil
        Task {
            do {
                placedNumber = try await store.submitOrder(
                    name: name, phone: phone.trimmingCharacters(in: .whitespaces),
                    telegram: telegram, comment: comment)
            } catch {
                failure = error.localizedDescription
            }
            sending = false
        }
    }

    private func placed(_ number: Int) -> some View {
        ContentUnavailableView {
            Label(Strings.english ? "Order #\(number) accepted" : "Заявка №\(number) принята", systemImage: "checkmark.circle.fill")
        } description: {
            Text(L("Менеджер свяжется с вами по указанному телефону и подтвердит наличие и итоговую цену."))
        } actions: {
            Button(L("Готово")) { dismiss() }.buttonStyle(.borderedProminent)
        }
    }
}

struct CartLineRow: View {
    @Environment(Store.self) private var store
    let item: Item
    let quantity: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(item.name).font(.subheadline)
            HStack {
                Stepper(value: Binding(
                    get: { quantity },
                    set: { store.setQuantity($0, for: item) }
                ), in: 0...99) {
                    Text(pieces(quantity)).font(.footnote).foregroundStyle(.secondary)
                }
                .fixedSize()
                Spacer()
                if let price = store.price(for: item) {
                    Text(money(price * quantity)).font(.subheadline.weight(.semibold))
                } else {
                    Text(L("нет в наличии")).font(.footnote).foregroundStyle(.orange)
                }
            }
        }
        .swipeActions {
            Button(L("Убрать"), role: .destructive) { store.setQuantity(0, for: item) }
        }
    }
}
