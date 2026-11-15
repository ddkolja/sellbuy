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
      pollTelegramLogin();
    } catch (_) {
      status.textContent = "Не удалось начать вход. Обновите страницу и попробуйте ещё раз.";
    }
  }

  async function pollTelegramLogin() {
    if (!loginChallenge) return;
    const status = document.getElementById("telegram-login-status");
    if (!status) return;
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
      if (!response.ok) throw new Error("HTTP " + response.status);
      const data = await response.json();
      if (data.status === "approved") {
        loginChallenge = null;
        localStorage.setItem("sb_uid", String(data.uid));
        localStorage.setItem("sb_role", data.role);
        status.textContent = "Вход подтверждён. Открываю панель…";
        location.replace(location.pathname + location.search + location.hash);
        return;
      }
    } catch (_) {
      status.textContent = "Ожидаю подтверждение. Если связь пропала, вкладка попробует ещё раз.";
    }
    setTimeout(pollTelegramLogin, document.hidden ? 4000 : 1500);
  }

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
      { id: "parser", href: "parser.html", title: "Наши цены", icon: "tag", subitems: [
        ["sources", "Источники"], ["master", "Мастер"], ["supplier", "Цены поставщиков"],
        ["final", "Итог для бота"], ["markup", "Наценка"], ["tilda", "Tilda"],
        ["avito", "Авито"], ["suspicious", "Спорные"], ["test", "Тест"],
      ] },
      { id: "catalog", href: "catalog.html", title: "Каталог", icon: "grid", subitems: [
        ["catalog", "Товары"], ["cats", "Категории"], ["dict", "Словарь распознавания"],
      ] },
      { id: "price_requests", href: "price_requests.html", title: "Запросы цен", icon: "inbox" },
      { id: "monitor", href: "monitor.html", title: "Мониторинг", icon: "pulse" },
      { id: "notification_sources", href: "notification_sources.html", title: "Источники уведомлений", icon: "list" },
      { id: "pricelist", href: "pricelist.html", title: "Мои прайсы", icon: "list", subitems: [
        ["sheets", "Google Sheets"], ["manual", "Ручной ввод"], ["list", "Список"],
      ] },
      { id: "autopost", href: "autopost.html", title: "Автопостинг", icon: "send" },
    ]},
    { group: "Розница", items: [
      { id: "retail", href: "retail.html", title: "Розница", icon: "grid", subitems: [
        ["shops", "Магазины"], ["catalog", "Каталог"],
        ["dropped", "Что отсеяно"], ["photos", "Без фото"], ["sources", "Один поставщик"], ["highlights", "Подсказки"], ["unparsed", "Карантин разбора"], ["parsing", "Разбор прайсов"],
      ] },
    ]},
    { group: "Инструменты", items: [
      { id: "analytics", href: "analytics.html", title: "Аналитика", icon: "chart", subitems: [
        ["demand", "Спрос"], ["supply", "Предложение"], ["velocity", "Горячие"],
        ["service", "Сервис"], ["search", "Поиск"], ["market", "Рынок"],
        ["sources", "Источники"], ["overview", "Активность"],
        ["bot", "Покупатели в боте"],
      ] },
      { id: "autoreply", href: "autoreply.html", title: "Автоответчик", icon: "bot" },
      { id: "templates", href: "templates.html", title: "Шаблоны", icon: "msg" },
      { id: "add_chat", href: "add_chat.html", title: "Добавить чат", icon: "plus" },
    ]},
  ];
  const BOTTOM = ["dashboard", "radar", "parser", "analytics"];

  const flat = NAV.flatMap(g => g.items);
  const withUid = (href) => {
    const url = new URL(href, location.href);
    const u = uid();
    if (u) url.searchParams.set("uid", String(u));
    return url.pathname + url.search + url.hash;
  };
  const subnav = (item, page) => !item.subitems ? "" :
    '<div class="subnav' + (item.id === page ? ' open' : '') + '" data-subnav="' + item.id + '">' +
    item.subitems.map(([tab, title]) =>
      '<a class="subnav-item" data-subtab="' + tab + '" href="' + withUid(item.href + '#' + tab) + '">' + title + '</a>'
    ).join("") + '</div>';
  function syncSubnav() {
    const tab = decodeURIComponent(location.hash.slice(1));
    document.querySelectorAll('.subnav-item').forEach(el => {
      const active = el.closest('.subnav').dataset.subnav === document.body.dataset.page && el.dataset.subtab === tab;
      el.classList.toggle('active', active);
      if (active) el.setAttribute('aria-current', 'page');
      else el.removeAttribute('aria-current');
    });
  }
  function setTabHash(tab) {
    if (location.hash !== '#' + tab) history.replaceState(null, '', location.pathname + location.search + '#' + tab);
    syncSubnav();
  }
  function tabFromHash(valid, fallback) {
    const tab = decodeURIComponent(location.hash.slice(1));
    return valid.includes(tab) ? tab : fallback;
  }

  // Роль пользователя: admin — вся панель, prices — только рабочее место «Цены»
  let ROLE = localStorage.getItem("sb_role") || "admin";
  const sessionCheck = fetch("/api/me").then(r => {
    if (r.status === 401 || r.status === 403) {
      showLoginGate(r.status === 403
        ? "У этого аккаунта нет доступа к панели. Войдите через Telegram под аккаунтом сотрудника."
        : undefined);
      return null;
    }
    return r.ok ? r.json() : null;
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

    const NAV_VIS = NAV;
    const navGroups = NAV_VIS.map(g =>
      '<div class="nav-group"><div class="nav-group-label">' + g.group + "</div>" +
      g.items.map(i =>
        '<a class="nav-item' + (i.id === page ? " active" : "") + '" href="' + withUid(i.href) + '">' +
        icons[i.icon] + "<span>" + i.title + "</span></a>" + subnav(i, page)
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

    const rest = flat.filter(i => !BOTTOM.includes(i.id));
    const activeBottom = flat.find(i => i.id === page && BOTTOM.includes(i.id));
    const sheet =
      '<div class="sheet-backdrop" onclick="SB.closeSheet()"></div>' +
      '<div class="sheet"><div class="sheet-handle"></div>' +
      (activeBottom ? subnav(activeBottom, page) : '') +
      rest.map(i => '<a class="nav-item' + (i.id === page ? " active" : "") + '" href="' + withUid(i.href) + '">' + icons[i.icon] + "<span>" + i.title + "</span></a>" + subnav(i, page)).join("") +
      (insideTg ? "" : '<div class="nav-item" onclick="SB.toggleTheme()"><span class="js-theme-icon" style="width:18px;height:18px;display:inline-flex">' + icons[effectiveTheme() === "dark" ? "sun" : "moon"] + "</span><span>Сменить тему</span></div>") +
      "</div>";

    const wrap = document.createElement("div");
    wrap.className = "app";
    wrap.innerHTML = sidebar + '<div style="flex:1;min-width:0">' + topbar + "</div>";
    const col = wrap.lastElementChild;
    document.body.insertBefore(wrap, main);
    col.appendChild(main);
    document.body.insertAdjacentHTML("beforeend", '<nav class="bottombar">' + bottomItems + "</nav>" + sheet);
    document.querySelector('.sheet').addEventListener('click', e => {
      if (e.target.closest('.subnav-item')) SB.closeSheet();
    });
    syncSubnav();
  }

  // ── Публичный API ─────────────────────────────────────────
  window.SB = {
    uid, insideTg, toast, toggleTheme, setTabHash, tabFromHash, syncSubnav,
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
