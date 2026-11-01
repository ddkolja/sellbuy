import SwiftUI

@main
struct VerandaBYApp: App {
    @State private var store = Store()

    var body: some Scene {
        WindowGroup {
            CatalogScreen()
                .environment(store)
                .tint(.blue)
        }
    }
}
