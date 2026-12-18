/* ═══════════════════════════════════════════════════════════
   SellBuy — общий каркас веб-панели
   Тема, авторизация, навигация, тосты, fetch-обёртка
   ═══════════════════════════════════════════════════════════ */
(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp;
  const insideTg = !!(tg && tg.initData);
  const root = document.documentElement;
  let loginGateRendered = false;
  let loginChallenge = null;
  let loginPollTimer = null;
  let loginPollInFlight = false;
  let loginRedirecting = false;

  function scheduleLoginPoll(delay) {
    clearTimeout(loginPollTimer);
    if (loginChallenge && !loginRedirecting) {
      loginPollTimer = setTimeout(pollTelegramLogin, delay);
    }
  }

  async function prepareTelegramLogin() {
    const button = document.getElementById("telegram-login-button");
    const fallback = document.getElementById("telegram-login-fallback");
    const status = document.getElementById("telegram-login-status");
    try {
      const response = await origFetch("/api/web-login/start", { method: "POST" });
      if (!response.ok) throw new Error("HTTP " + response.status);
      loginChallenge = await response.json();
      button.href = loginChallenge.telegram_url;
      button.textContent = "Войти через Telegram";
      button.removeAttribute("aria-disabled");
      fallback.href = loginChallenge.telegram_web_url;
      fallback.hidden = false;
      status.textContent = "Нажмите кнопку и подтвердите вход в Telegram. Эта вкладка откроет панель сама.";
      await pollTelegramLogin();
    } catch (_) {
      status.textContent = "Не удалось начать вход. Обновите страницу и попробуйте ещё раз.";
    }
  }

  async function pollTelegramLogin() {
    if (!loginChallenge || loginPollInFlight || loginRedirecting) return;
    const status = document.getElementById("telegram-login-status");
    if (!status) return;
    clearTimeout(loginPollTimer);
    loginPollInFlight = true;
    try {
      const response = await origFetch("/api/web-login/claim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          challenge: loginChallenge.challenge,
          browser_secret: loginChallenge.browser_secret,
        }),
      });
      if (response.status === 410) {
        loginChallenge = null;
        status.textContent = "Время входа истекло. Обновите страницу и попробуйте ещё раз.";
        return;
      }
      if (response.status === 403) {
        loginChallenge = null;
        status.textContent = "У этого аккаунта нет доступа к панели.";
        return;
      }
      if (response.status === 401) {
        status.textContent = "Ожидаю подтверждение в Telegram…";
        return;
      }
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      if (data.status === "approved") {
        // claim выдаёт cookie; переход возможен только если браузер его сохранил.
        const meResponse = await origFetch("/api/me", { cache: "no-store" });
        if (meResponse.status === 403) {
          loginChallenge = null;
          status.textContent = "У этого аккаунта нет доступа к панели.";
          return;
        }
        if (!meResponse.ok) throw new Error("Session cookie was not accepted");
        const me = await meResponse.json();
        if (!me.uid || !me.role || me.uid !== data.uid) {
          throw new Error("Session identity mismatch");
        }
        loginRedirecting = true;
        loginChallenge = null;
        localStorage.setItem("sb_uid", String(me.uid));
        localStorage.setItem("sb_role", me.role);
        status.textContent = "Вход подтверждён. Открываю панель…";
        location.replace("/index.html");
        return;
      }
    } catch (_) {
      status.textContent = "Не удалось завершить вход. Проверяю соединение и повторю попытку…";
    } finally {
      loginPollInFlight = false;
      scheduleLoginPoll(document.hidden ? 4000 : 1500);
    }
  }

  // Фоновые таймеры замедляются, пока открыт Telegram. При возврате проверяем сразу.
  window.addEventListener("focus", pollTelegramLogin);
  window.addEventListener("pageshow", pollTelegramLogin);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) pollTelegramLogin();
  });

  function showLoginGate(message) {
    const render = () => {
      if (loginGateRendered) return;
      loginGateRendered = true;
      localStorage.removeItem("sb_token");
      localStorage.removeItem("sb_role");
      localStorage.removeItem("sb_uid");
      document.cookie = "sb_token=; path=/; max-age=0; SameSite=Lax; Secure";
      document.body.innerHTML =
        '<div class="login-gate"><div class="lg-card">' +
        '<div class="lg-logo">S</div>' +
        '<h1 style="margin-bottom:8px">Вход в SellBuy</h1>' +
        '<p class="muted" style="margin-bottom:18px">' +
        (message || "Сессия отсутствует или закончилась. Подтвердите вход через Telegram.") +
        '</p>' +
        '<a id="telegram-login-button" class="btn block" href="#" aria-disabled="true" onclick="return this.getAttribute(\'aria-disabled\') !== \'true\'">Подготавливаю вход…</a>' +
        '<a id="telegram-login-fallback" href="#" target="_blank" rel="noopener" hidden style="display:block;margin-top:14px;font-size:13px">Открыть Telegram в браузере</a>' +
        '<p id="telegram-login-status" class="muted" style="margin-top:14px;font-size:12px">Подготовка безопасного входа…</p>' +
        '</div></div>';
      prepareTelegramLogin();
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render, { once: true });
    else render();
  }

  // ── Тема ──────────────────────────────────────────────────
  if (insideTg) {
    root.dataset.tg = "1";
    const applyTg = () => { root.dataset.theme = tg.colorScheme === "dark" ? "dark" : "light"; };
    applyTg();
    tg.onEvent && tg.onEvent("themeChanged", applyTg);
    tg.expand && tg.expand();
  } else {
    const saved = localStorage.getItem("sb_theme");
    if (saved) root.dataset.theme = saved;
  }

  function effectiveTheme() {
    if (root.dataset.theme) return root.dataset.theme;
    return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function toggleTheme() {
    const next = effectiveTheme() === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("sb_theme", next);
    document.querySelectorAll(".js-theme-icon").forEach(el => { el.innerHTML = icons[next === "dark" ? "sun" : "moon"]; });
  }

  // ── Токен из URL → localStorage + cookie ──────────────────
  const params = new URLSearchParams(location.search);
  if (params.get("token")) {
    const tok = params.get("token");
    localStorage.setItem("sb_token", tok);
    document.cookie = "sb_token=" + encodeURIComponent(tok) + "; path=/; max-age=" + 60 * 60 * 24 * 30 + "; SameSite=Lax; Secure";
    params.delete("token");
    history.replaceState(null, "", location.pathname + (params.toString() ? "?" + params.toString() : "") + location.hash);
  }

  // ── Идентификация пользователя ────────────────────────────
  function uid() {
    const fromQuery = parseInt(new URLSearchParams(location.search).get("uid") || "0");
    if (fromQuery) return fromQuery;
    if (insideTg && tg.initDataUnsafe && tg.initDataUnsafe.user) return tg.initDataUnsafe.user.id;
    const tok = localStorage.getItem("sb_token") || "";
    const p = tok.split(":");
    if (p.length === 3) return parseInt(p[0]) || 0;
    return parseInt(localStorage.getItem("sb_uid") || "0") || 0;
  }

  const authorized = () => insideTg || !!localStorage.getItem("sb_token") || !!localStorage.getItem("sb_uid");

  // ── fetch: авто-подстановка авторизации для /api/ ─────────
  const origFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    try {
      const url = typeof input === "string" ? input : input.url;
      const u = new URL(url, location.origin);
      if (u.origin === location.origin && u.pathname.startsWith("/api/")) {
        init = init || {};
        const h = new Headers(init.headers || (typeof input !== "string" ? input.headers : undefined));
        if (insideTg) h.set("X-Init-Data", tg.initData);
        const tok = localStorage.getItem("sb_token");
        if (tok) h.set("X-Auth-Token", tok);
        init.headers = h;
      }
    } catch (e) { /* не мешаем чужим запросам */ }
    return origFetch(input, init);
  };

  // ── Тосты ─────────────────────────────────────────────────
  function toast(msg, type, ms) {
    let box = document.getElementById("sb-toasts");
    if (!box) { box = document.createElement("div"); box.id = "sb-toasts"; document.body.appendChild(box); }
    const t = document.createElement("div");
    t.className = "toast" + (type ? " " + type : "");
    t.textContent = String(msg);
    box.appendChild(t);
    setTimeout(() => { t.classList.add("leaving"); setTimeout(() => t.remove(), 300); }, ms || 2600);
  }
  window.alert = (m) => toast(m);

  // ── Иконки (набор stroke-иконок) ─────────────────────────
  const I = (d) => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + d + "</svg>";
  const icons = {
    home: I('<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>'),
    radar: I('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="0.5" fill="currentColor"/><path d="M12 3v4.5"/>'),
    inbox: I('<path d="M3 13h5l2 3h4l2-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>'),
    tag: I('<path d="M3 11V3h8l10 10-8 8z"/><circle cx="7.5" cy="7.5" r="1.2" fill="currentColor"/>'),
    chart: I('<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/>'),
    list: I('<rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M8.5 8h7M8.5 12h7M8.5 16h4"/>'),
    send: I('<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>'),
    bot: I('<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3" r="1" fill="currentColor"/><circle cx="9" cy="13.5" r="1" fill="currentColor"/><circle cx="15" cy="13.5" r="1" fill="currentColor"/>'),
    msg: I('<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5c-1.6 0-3.1-.4-4.4-1.2L3 20l1.2-5.1A8.5 8.5 0 1 1 21 11.5z"/>'),
    plus: I('<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>'),
    more: I('<circle cx="5" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1.6" fill="currentColor" stroke="none"/>'),
    moon: I('<path d="M20 13A8 8 0 1 1 11 4a6.5 6.5 0 0 0 9 9z"/>'),
    sun: I('<circle cx="12" cy="12" r="4.5"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M19.1 4.9l-1.8 1.8M6.7 17.3l-1.8 1.8"/>'),
    key: I('<circle cx="8" cy="15" r="4.5"/><path d="M11.5 11.5 21 2M15 5l3 3"/>'),
    pulse: I('<path d="M3 12h4l2.5-7 5 14 2.5-7H21"/>'),
    users: I('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.4c2.2.7 3.5 2.6 3.5 5.6"/>'),
    grid: I('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
  };

  // ── Структура навигации ───────────────────────────────────
  const NAV = [
    { group: "Обзор", items: [
      { id: "dashboard", href: "index.html", title: "Дашборд", icon: "home" },
    ]},
    { group: "Мониторинг", items: [
      { id: "radar", href: "radar.html", title: "Радар", icon: "radar" },
      { id: "requests", href: "requests.html", title: "Запросы", icon: "inbox" },
    ]},
    { group: "Торговля", items: [
      { id: "parser", href: "parser.html", title: "Наши цены", icon: "tag" },
      { id: "catalog", href: "catalog.html", title: "Каталог", icon: "grid" },
      { id: "monitor", href: "monitor.html", title: "Мониторинг", icon: "pulse" },
      { id: "pricelist", href: "pricelist.html", title: "Мои прайсы", icon: "list" },
      { id: "autopost", href: "autopost.html", title: "Автопостинг", icon: "send" },
    ]},
    { group: "Клиенты", items: [
      { id: "clients", href: "clients.html", title: "Клиенты", icon: "users", admin: true },
    ]},
    { group: "Инструменты", items: [
      { id: "analytics", href: "analytics.html", title: "Аналитика", icon: "chart" },
      { id: "autoreply", href: "autoreply.html", title: "Автоответчик", icon: "bot" },
      { id: "templates", href: "templates.html", title: "Шаблоны", icon: "msg" },
      { id: "add_chat", href: "add_chat.html", title: "Добавить чат", icon: "plus" },
    ]},
  ];
  const BOTTOM = ["dashboard", "radar", "parser", "analytics"];

  const flat = NAV.flatMap(g => g.items);
  const withUid = (href) => {
    const u = uid();
    return u ? href + "?uid=" + u : href;
  };

  // Роль пользователя: admin — вся панель, prices — только рабочее место «Цены»
  let ROLE = localStorage.getItem("sb_role") || "admin";
  const sessionCheck = insideTg ? Promise.resolve() : fetch("/api/me").then(r => {
    if (r.status === 401 || r.status === 403) {
      showLoginGate(r.status === 403
        ? "У этого аккаунта нет доступа к панели. Войдите через Telegram под аккаунтом сотрудника."
        : undefined);
      return null;
    }
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }).then(d => {
    if (d && d.role && d.role !== ROLE) {
      ROLE = d.role;
      localStorage.setItem("sb_role", ROLE);
    }
    if (d && d.uid) localStorage.setItem("sb_uid", String(d.uid));
  }).catch(() => {
    showLoginGate("Не удалось проверить вход. Проверьте соединение и обновите страницу.");
  });


  // ── Отрисовка каркаса ─────────────────────────────────────
  function shell() {
    const page = document.body.dataset.page || "";
    const title = document.body.dataset.title || (flat.find(i => i.id === page) || {}).title || "SellBuy";
    const main = document.querySelector("main.app-main");
    if (!main) return;

    // Гейт: страница требует входа, а его нет
    if (!authorized() && !document.body.hasAttribute("data-noauth")) {
      showLoginGate();
      return;
    }

    const NAV_VIS = NAV.map(g => ({ ...g, items: g.items.filter(i => !i.admin || ROLE === "admin") })).filter(g => g.items.length);
    const navGroups = NAV_VIS.map(g =>
      '<div class="nav-group"><div class="nav-group-label">' + g.group + "</div>" +
      g.items.map(i =>
        '<a class="nav-item' + (i.id === page ? " active" : "") + '" href="' + withUid(i.href) + '">' +
        icons[i.icon] + "<span>" + i.title + "</span></a>"
      ).join("") + "</div>"
    ).join("");

    const sidebar =
      '<aside class="sidebar">' +
      '<div class="logo"><div class="logo-mark">S</div><span>SellBuy</span></div>' +
      navGroups +
      '<div class="sidebar-footer"><button class="btn secondary sm block" onclick="SB.toggleTheme()"><span class="js-theme-icon">' +
      icons[effectiveTheme() === "dark" ? "sun" : "moon"] + "</span> Тема</button></div>" +
      "</aside>";

    const topbar =
      '<header class="topbar">' +
      '<div class="topbar-title">' + title + "</div>" +
      (insideTg ? "" : '<button class="btn icon ghost" onclick="SB.toggleTheme()"><span class="js-theme-icon">' + icons[effectiveTheme() === "dark" ? "sun" : "moon"] + "</span></button>") +
      "</header>";

    const BOTTOM_VIS = BOTTOM;
    const bottomItems = BOTTOM_VIS.map(id => {
      const i = flat.find(x => x.id === id);
      return '<a class="tab-item' + (i.id === page ? " active" : "") + '" href="' + withUid(i.href) + '">' + icons[i.icon] + "<span>" + i.title + "</span></a>";
    }).join("") +
      '<div class="tab-item" onclick="SB.openSheet()">' + icons.more + "<span>Ещё</span></div>";

    const rest = flat.filter(i => !BOTTOM.includes(i.id) && (!i.admin || ROLE === "admin"));
    const sheet =
      '<div class="sheet-backdrop" onclick="SB.closeSheet()"></div>' +
      '<div class="sheet"><div class="sheet-handle"></div>' +
      rest.map(i => '<a class="nav-item' + (i.id === page ? " active" : "") + '" href="' + withUid(i.href) + '">' + icons[i.icon] + "<span>" + i.title + "</span></a>").join("") +
      (insideTg ? "" : '<div class="nav-item" onclick="SB.toggleTheme()"><span class="js-theme-icon" style="width:18px;height:18px;display:inline-flex">' + icons[effectiveTheme() === "dark" ? "sun" : "moon"] + "</span><span>Сменить тему</span></div>") +
      "</div>";

    const wrap = document.createElement("div");
    wrap.className = "app";
    wrap.innerHTML = sidebar + '<div style="flex:1;min-width:0">' + topbar + "</div>";
    const col = wrap.lastElementChild;
    document.body.insertBefore(wrap, main);
    col.appendChild(main);
    document.body.insertAdjacentHTML("beforeend", '<nav class="bottombar">' + bottomItems + "</nav>" + sheet);
  }

  // ── Публичный API ─────────────────────────────────────────
  window.SB = {
    uid, insideTg, toast, toggleTheme,
    authorized,
    openSheet: () => document.body.classList.add("sheet-open"),
    closeSheet: () => document.body.classList.remove("sheet-open"),
    fmt: (n) => (n == null ? "—" : Number(n).toLocaleString("ru-RU")),
    esc: (s) => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])),
    api: async function (path, opts) {
      const r = await fetch(path, opts);
      if (r.status === 401 || r.status === 403) {
        showLoginGate(r.status === 403
          ? "У этого аккаунта нет доступа к разделу. Войдите через Telegram под аккаунтом сотрудника."
          : undefined);
        // Telegram Desktop восстанавливает вкладку мини-аппа из кэша БЕЗ initData —
        // сессия «протухла». Лечится только переоткрытием мини-аппа.
        // (в обычном браузере tg тоже существует, но platform === 'unknown')
        if (tg && !tg.initData && tg.platform && tg.platform !== 'unknown') {
          toast("Сессия Telegram протухла: закрой мини-приложение и открой заново", "error", 6000);
        } else {
          toast("Нет доступа: открой панель по ссылке из бота (/web)", "error", 4000);
        }
        throw new Error("unauthorized");
      }
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    },
  };

  sessionCheck.then(() => {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", shell);
    else shell();
  });
})();
