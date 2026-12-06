const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = fs.readFileSync(path.join(__dirname, "app.js"), "utf8");

function response(status, data) {
  return { status, ok: status >= 200 && status < 300, json: async () => data };
}

async function flush() {
  for (let i = 0; i < 8; i++) await Promise.resolve();
  await new Promise(resolve => setImmediate(resolve));
}

function harness(claim) {
  const events = {};
  const elements = Object.fromEntries(
    ["telegram-login-button", "telegram-login-fallback", "telegram-login-status"].map(id => [id, {
      textContent: "", href: "", hidden: true, removeAttribute() {},
    }]),
  );
  const stored = new Map();
  const calls = [];
  const redirects = [];
  const document = {
    readyState: "complete",
    hidden: false,
    documentElement: { dataset: {} },
    body: { innerHTML: "", dataset: {}, hasAttribute: () => false },
    getElementById: id => elements[id],
    querySelector: () => null,
    addEventListener: (name, fn) => { events[name] = fn; },
  };
  const fetch = async (url, options) => {
    calls.push(url);
    if (url === "/api/me") return response(calls.includes("/api/web-login/claim") && claim.approved ? 200 : 401,
      { uid: 42, role: "admin" });
    if (url === "/api/web-login/start") return response(200, {
      challenge: "challenge", browser_secret: "secret",
      telegram_url: "https://t.me/example?start=login_challenge",
      telegram_web_url: "https://web.telegram.org/",
    });
    if (url === "/api/web-login/claim") return claim.next(options);
    throw new Error("Unexpected URL " + url);
  };
  const window = { fetch, addEventListener: (name, fn) => { events[name] = fn; } };
  const context = {
    window, document, fetch: (...args) => window.fetch(...args), localStorage: {
      getItem: key => stored.get(key) || null,
      setItem: (key, value) => stored.set(key, value),
      removeItem: key => stored.delete(key),
    },
    location: { search: "", pathname: "/", hash: "", origin: "https://example.test",
      replace: target => redirects.push(target) },
    history: { replaceState() {} },
    matchMedia: () => ({ matches: false }),
    setTimeout: () => 1,
    clearTimeout() {},
    URL, URLSearchParams, Headers,
  };
  vm.runInNewContext(script, context);
  return { events, elements, stored, calls, redirects, document };
}

test("возврат из Telegram сразу завершает вход и открывает панель", async () => {
  const claim = { approved: false, next: async () => claim.approved
    ? response(200, { status: "approved", uid: 42, role: "admin" })
    : response(401) };
  const h = harness(claim);
  await flush();
  assert.equal(h.elements["telegram-login-button"].href,
    "https://t.me/example?start=login_challenge");
  assert.equal(h.redirects.length, 0);

  claim.approved = true;
  await h.events.focus();
  await flush();
  assert.deepEqual(h.redirects, ["/index.html"],
    JSON.stringify({ calls: h.calls, status: h.elements["telegram-login-status"].textContent }));
  assert.equal(h.stored.get("sb_uid"), "42");
});

test("истёкшая ссылка останавливает опрос и не открывает панель", async () => {
  const claim = { approved: false, next: async () => response(410) };
  const h = harness(claim);
  await flush();
  await h.events.focus();
  await flush();
  assert.equal(h.calls.filter(url => url === "/api/web-login/claim").length, 1);
  assert.equal(h.redirects.length, 0);
  assert.match(h.elements["telegram-login-status"].textContent, /истекло/);
});

test("возврат фоновой вкладки проверяет вход один раз", async () => {
  const claim = { approved: false, next: async () => claim.approved
    ? response(200, { status: "approved", uid: 42, role: "admin" })
    : response(401) };
  const h = harness(claim);
  await flush();
  claim.approved = true;
  h.document.hidden = false;
  await h.events.visibilitychange();
  await flush();
  await h.events.focus();
  await h.events.pageshow();
  assert.deepEqual(h.redirects, ["/index.html"]);
  assert.equal(h.calls.filter(url => url === "/api/web-login/claim").length, 2);
});
