import SwiftUI
import WebKit

@MainActor
final class PanelWebStore: ObservableObject {
    @Published var loading = true
    @Published var error: String?
    @Published var needsLogin = false
    let webView: WKWebView
    private let initialURL: URL
    private var started = false

    init(url: URL) {
        initialURL = url
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.defaultWebpagePreferences.allowsContentJavaScript = true
        let css = """
        .sidebar,.topbar,.bottombar,.sheet,.sheet-backdrop {display:none!important}
        .app-main {padding:16px!important;max-width:none!important}
        .app-main>.container {padding:0!important;max-width:none!important}
        .mobile-section-picker {top:0!important}
        """
        let script = """
        const style = document.createElement('style');
        style.textContent = \(String(reflecting: css));
        document.documentElement.appendChild(style);
        """
        configuration.userContentController.addUserScript(
            WKUserScript(source: script, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
        )
        webView = WKWebView(frame: .zero, configuration: configuration)
        webView.allowsBackForwardNavigationGestures = true
    }

    func startIfNeeded() {
        guard !started else { return }
        started = true
        webView.load(URLRequest(url: initialURL))
    }

    func reload() { webView.reload() }
}

struct PanelPage: View {
    let route: PanelRoute
    @StateObject private var store: PanelWebStore

    init(route: PanelRoute) {
        self.route = route
        _store = StateObject(wrappedValue: PanelWebStore(url: route.url))
    }

    var body: some View {
        ZStack {
            Color(red: 0.96, green: 0.97, blue: 0.98).ignoresSafeArea()
            PanelWebView(store: store)
            if store.loading {
                ProgressView("Загрузка…")
                    .padding(20)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 16))
            }
            if let error = store.error {
                ContentUnavailableView {
                    Label("Нет соединения", systemImage: "wifi.exclamationmark")
                } description: {
                    Text(error)
                } actions: {
                    Button("Повторить") { store.error = nil; store.reload() }
                }
            }
        }
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { store.reload() } label: {
                    Image(systemName: "arrow.clockwise")
                }
                .accessibilityLabel("Обновить данные")
            }
        }
        .onAppear {
            if store.needsLogin { store.reload() }
        }
    }
}

private struct PanelWebView: UIViewRepresentable {
    @ObservedObject var store: PanelWebStore

    func makeCoordinator() -> Coordinator { Coordinator(store: store) }

    func makeUIView(context: Context) -> WKWebView {
        store.webView.navigationDelegate = context.coordinator
        store.webView.uiDelegate = context.coordinator
        store.startIfNeeded()
        return store.webView
    }

    func updateUIView(_ view: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        private let store: PanelWebStore
        init(store: PanelWebStore) { self.store = store }

        func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
            store.loading = true
            store.error = nil
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            store.loading = false
            webView.evaluateJavaScript("Boolean(document.querySelector('.login-gate'))") { result, _ in
                self.store.needsLogin = (result as? Bool) == true
            }
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            store.loading = false
            store.error = error.localizedDescription
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            store.loading = false
            store.error = error.localizedDescription
        }

        func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard let url = navigationAction.request.url else { return .cancel }
            if url.scheme == "tg" || url.scheme == "telegram" {
                await UIApplication.shared.open(url)
                return .cancel
            } else if let scheme = url.scheme, ["http", "https"].contains(scheme), url.host != "sellbuybot.dieza.net" {
                await UIApplication.shared.open(url)
                return .cancel
            } else {
                return .allow
            }
        }

        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if navigationAction.targetFrame == nil, let url = navigationAction.request.url {
                webView.load(URLRequest(url: url))
            }
            return nil
        }
    }
}
