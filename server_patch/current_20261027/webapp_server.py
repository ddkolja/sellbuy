"""
Web App сервер на aiohttp.
Раздаёт HTML-страницы и API-эндпоинты для Telegram Mini Apps.
"""
import hmac
import hashlib
import asyncio
import json
import re
import logging
import urllib.parse
import secrets
import time
from pathlib import Path
from bot_usage_reader import read_bot_usage, read_customer_registry
from novelty_reader import read_iphone_candidates

import os
import ssl
import importlib.util
import sys

from aiohttp import web

from config import BOT_TOKEN, WEBAPP_PORT, WEBAPP_URL, PREDEFINED_CHATS
from database import (
    get_radar_settings, save_radar_settings,
    get_autopost_settings, get_autoreply_settings,
    get_pricelist, get_categories_tree, get_monitored_chats,
    get_analytics_price_stats, get_analytics_timeline, get_analytics_categories_stats,
    get_analytics_demand, get_analytics_supply, get_analytics_margin, get_analytics_service,
    search_listings, search_demand_counts, search_supply_prices, get_popular_positions,
    get_demand_position_detail, get_analytics_demand_paged, get_demand_top_brands,
    get_analytics_supply_sellers, get_analytics_service_categories,
    get_analytics_overview_v2, search_autocomplete,
    get_stats,
    get_templates, get_template, add_template, update_template, delete_template,
    get_filter_presets, save_filter_preset, delete_filter_preset,
    get_autoreply_rules, save_autoreply_rule, delete_autoreply_rule, toggle_autoreply_rule,
    # ── аналитика v2 ──
    get_marketplace_overview, get_analytics_velocity,
    get_analytics_chat_activity, get_analytics_price_history,
    get_analytics_timeline_extended, get_analytics_price_stats_v2,
    get_parser_stats_v2,
    aggregate_old_listings,  # #4: принудительная агрегация
    get_dashboard_summary,
    get_parser_monitor,
)

_bot = None

logger = logging.getLogger(__name__)
WEBAPP_DIR = Path(__file__).parent / "webapp"
if "/root/pricebot" not in sys.path:
    sys.path.insert(0, "/root/pricebot")
_routing_spec = importlib.util.spec_from_file_location("price_request_routing", "/root/pricebot/request_routing.py")
_routing = importlib.util.module_from_spec(_routing_spec)
_routing_spec.loader.exec_module(_routing)

NOTIFICATION_SOURCES_PATH = Path('/opt/veranda-product-scout/sources.json')


async def api_notification_sources(request: web.Request) -> web.Response:
    """Separate, owner-managed allowlists for seller ideas and product news."""
    if request.get('role') != 'admin':
        raise web.HTTPForbidden(text='Источники уведомлений доступны только владельцу')
    try:
        current = json.loads(NOTIFICATION_SOURCES_PATH.read_text())
    except (OSError, ValueError) as exc:
        logger.error('Notification source config is invalid: %s', exc)
        raise web.HTTPInternalServerError(text='Не удалось прочитать источники')
    if request.method == 'GET':
        return web.json_response(current, headers=cors_headers())
    if not _same_origin(request):
        raise web.HTTPForbidden(text='Неверный источник запроса')
    try:
        incoming = await request.json()
        for key, identity in (('seller_groups', 'id'), ('news_channels', 'username')):
            updates = incoming[key]
            if not isinstance(updates, list) or len(updates) != len(current[key]):
                raise ValueError('Список источников не совпадает с текущим')
            enabled_by_id = {}
            for item in updates:
                if not isinstance(item, dict) or type(item.get('enabled')) is not bool:
                    raise ValueError('Некорректное состояние источника')
                source_id = item.get(identity)
                if source_id in enabled_by_id:
                    raise ValueError('Повторяющийся источник')
                enabled_by_id[source_id] = item['enabled']
            if set(enabled_by_id) != {item[identity] for item in current[key]}:
                raise ValueError('Добавление источников требует отдельной проверки')
            for item in current[key]:
                item['enabled'] = enabled_by_id[item[identity]]
        if {item['id'] for item in current['seller_groups']} & {item['id'] for item in current['news_channels']}:
            raise ValueError('Списки продавцов и новостей не могут пересекаться')
    except (KeyError, TypeError, ValueError) as exc:
        return web.json_response({'error': str(exc)}, status=400, headers=cors_headers())
    temp = NOTIFICATION_SOURCES_PATH.with_suffix('.tmp')
    temp.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n')
    temp.replace(NOTIFICATION_SOURCES_PATH)
    return web.json_response(current, headers=cors_headers())


async def api_price_request_routing(request: web.Request) -> web.Response:
    """Owner-only routing settings for customer price requests."""
    if request.get("role") != "admin":
        raise web.HTTPForbidden(text="Настройки запросов доступны только владельцу")
    if request.method == "GET":
        try:
            config = _routing.load_config()
        except (OSError, ValueError) as exc:
            logger.error("Price request routing config is invalid: %s", exc)
            raise web.HTTPInternalServerError(text="Не удалось прочитать настройки")
        return web.json_response({"config": config, "catalog": _routing.catalog_positions()}, headers=cors_headers())
    if not _same_origin(request):
        raise web.HTTPForbidden(text="Неверный источник запроса")
    try:
        config = _routing.save_config(await request.json())
    except (ValueError, TypeError, OverflowError) as exc:
        return web.json_response({"error": str(exc)}, status=400, headers=cors_headers())
    return web.json_response({"config": config}, headers=cors_headers())


def verify_init_data(init_data: str) -> dict | None:
    """Верифицирует Telegram Web App initData и возвращает данные пользователя"""
    try:
        params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        hash_val = params.pop("hash", "")
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(expected, hash_val):
            user_raw = params.get("user", "{}")
            return json.loads(user_raw)
        return None
    except Exception:
        return None


def cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, PATCH, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Init-Data, X-Auth-Token",
    }


# ── Веб-авторизация (токен для браузера) ────────────────────

_WEB_SECRET = hmac.new(b"sellbuy-web-auth", BOT_TOKEN.encode(), hashlib.sha256).digest()
WEB_TOKEN_TTL = 60 * 60 * 24 * 30  # 30 дней
WEB_LOGIN_TTL = 5 * 60
_web_login_pending: dict[str, dict] = {}


def _purge_web_logins() -> None:
    now = time.time()
    for challenge, entry in list(_web_login_pending.items()):
        if entry["expires"] <= now:
            _web_login_pending.pop(challenge, None)


def approve_web_login(challenge: str, user_id: int) -> bool:
    """Подтверждает ожидающий вход после явного нажатия в Telegram."""
    _purge_web_logins()
    entry = _web_login_pending.get(challenge)
    if not entry or entry["uid"] is not None or _user_role(user_id) == "none":
        return False
    entry["uid"] = user_id
    return True


def _same_origin(request: web.Request) -> bool:
    expected = urllib.parse.urlsplit(WEBAPP_URL)
    return request.headers.get("Origin") == f"{expected.scheme}://{expected.netloc}"


async def api_web_login_start(request: web.Request) -> web.Response:
    """Создаёт запрос входа, привязанный к секрету открытой вкладки."""
    if not _same_origin(request):
        raise web.HTTPForbidden()
    _purge_web_logins()
    if len(_web_login_pending) >= 500:
        raise web.HTTPTooManyRequests()
    challenge = secrets.token_urlsafe(18)
    browser_secret = secrets.token_urlsafe(32)
    _web_login_pending[challenge] = {
        "secret_hash": hashlib.sha256(browser_secret.encode()).digest(),
        "expires": time.time() + WEB_LOGIN_TTL,
        "uid": None,
    }
    response = web.json_response({
        "challenge": challenge,
        "browser_secret": browser_secret,
        "telegram_url": f"tg://resolve?domain=SellerBuyerPriceBot&start=login_{challenge}",
        "telegram_web_url": f"https://t.me/SellerBuyerPriceBot?start=login_{challenge}",
    })
    response.headers["Cache-Control"] = "no-store"
    return response


async def api_web_login_claim(request: web.Request) -> web.Response:
    """Выдаёт HttpOnly-сессию только исходной вкладке после подтверждения."""
    if not _same_origin(request):
        raise web.HTTPForbidden()
    data = await request.json()
    challenge = str(data.get("challenge", ""))
    browser_secret = str(data.get("browser_secret", ""))
    _purge_web_logins()
    entry = _web_login_pending.get(challenge)
    if not entry or not hmac.compare_digest(
        entry["secret_hash"], hashlib.sha256(browser_secret.encode()).digest()
    ):
        raise web.HTTPGone()
    uid = entry["uid"]
    if uid is None:
        return web.json_response({"status": "pending"}, headers={"Cache-Control": "no-store"})
    role = _user_role(uid)
    _web_login_pending.pop(challenge, None)
    if role == "none":
        raise web.HTTPForbidden()
    response = web.json_response({
        "status": "approved", "uid": uid, "role": role,
        "redirect": "/index.html" if role == "admin" else "/prices.html",
    })
    response.set_cookie(
        "sb_session", make_web_token(uid), max_age=WEB_TOKEN_TTL,
        secure=True, httponly=True, samesite="Lax", path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def make_web_token(user_id: int, ttl: int = WEB_TOKEN_TTL) -> str:
    """Выпускает подписанный токен для входа в веб-интерфейс."""
    import time
    exp = int(time.time()) + ttl
    payload = f"{user_id}:{exp}"
    sig = hmac.new(_WEB_SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_web_token(token: str) -> int | None:
    """Проверяет токен, возвращает user_id или None."""
    import time
    try:
        uid_s, exp_s, sig = token.split(":")
        payload = f"{uid_s}:{exp_s}"
        expected = hmac.new(_WEB_SECRET, payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return None
        if int(exp_s) < time.time():
            return None
        return int(uid_s)
    except Exception:
        return None


def _request_auth_uid(request: web.Request) -> int | None:
    """Извлекает авторизованного пользователя из запроса:
    1) Telegram WebApp initData (заголовок X-Init-Data);
    2) веб-токен (X-Auth-Token / cookie sb_token / ?token=)."""
    init_data = request.headers.get("X-Init-Data", "")
    if init_data:
        user = verify_init_data(init_data)
        if user and user.get("id"):
            return int(user["id"])
    # cookie годится только для GET: иначе чужой сайт мог бы выполнить
    # изменяющий запрос от имени залогиненного сотрудника (CSRF)
    token = (
        request.headers.get("X-Auth-Token")
        or request.query.get("token", "")
        or (request.cookies.get("sb_token") if request.method in ("GET", "HEAD") else "")
    )
    if token:
        return verify_web_token(token)
    session = request.cookies.get("sb_session")
    if session and (request.method in ("GET", "HEAD") or _same_origin(request)):
        return verify_web_token(session)
    return None


# Сотрудник работает со всем, но необратимые операции (удаление чатов,
# источников, очистка прайса, снос шаблонов/правил) — только у владельца.
_STAFF_FORBIDDEN = (
    "/api/parser/sources/delete", "/api/parser/clear", "/api/pricelist/clear",
    "/api/my_chats/delete", "/api/chats/delete", "/api/templates/delete",
    "/api/radar/presets", "/api/autoreply/delete", "/api/markup/delete",
)


def _user_role(uid: int) -> str:
    from config import ADMIN_IDS, PRICE_MANAGERS
    if uid in set(ADMIN_IDS):
        return "admin"
    if uid in set(PRICE_MANAGERS):
        return "staff"
    return "none"


@web.middleware
async def auth_middleware(request: web.Request, handler):
    """Закрывает /api/* от неавторизованных запросов."""
    if request.method == "OPTIONS" or not request.path.startswith("/api/"):
        return await handler(request)
    # Публичный список категорий витрины — его читает клиентский pricebot
    if request.path == "/api/client-categories" and request.method == "GET":
        return await handler(request)
    if request.path in ("/api/web-login/start", "/api/web-login/claim") and request.method == "POST":
        return await handler(request)
    uid = _request_auth_uid(request)
    if uid is None:
        return web.json_response(
            {"error": "unauthorized", "detail": "Открой веб-панель по ссылке из бота (/web) или через меню бота."},
            status=401, headers=cors_headers(),
        )
    request["auth_uid"] = uid
    role = _user_role(uid)
    request["role"] = role
    if role == "none":
        return web.json_response(
            {"error": "forbidden", "detail": "Нет доступа к панели."},
            status=403, headers=cors_headers())
    _m = re.search(r"/(\d{6,})(?:/|$)", request.path)
    if _m and role != "admin" and int(_m.group(1)) != uid:
        return web.json_response(
            {"error": "forbidden", "detail": "Чужие данные недоступны."},
            status=403, headers=cors_headers())
    if role == "staff" and (
            request.method == "DELETE"
            or request.path.startswith(_STAFF_FORBIDDEN)):
        return web.json_response(
            {"error": "forbidden",
             "detail": "Удаление доступно только владельцу — обратитесь к нему."},
            status=403, headers=cors_headers())
    return await handler(request)


async def serve_index(request: web.Request) -> web.Response:
    """GET / — отдаёт дашборд (index.html)."""
    request.match_info["filename"] = "index.html"
    return await serve_html(request)


async def serve_static(request: web.Request) -> web.Response:
    """Отдаёт статику из webapp/static/ с no-cache (обновления сразу видны)."""
    filename = request.match_info.get("filename", "")
    path = (WEBAPP_DIR / "static" / filename).resolve()
    static_dir = (WEBAPP_DIR / "static").resolve()
    if static_dir not in path.parents or not path.is_file():
        raise web.HTTPNotFound()
    ctype = {
        ".css": "text/css", ".js": "application/javascript",
        ".svg": "image/svg+xml", ".png": "image/png",
    }.get(path.suffix, "application/octet-stream")
    headers = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
    return web.Response(body=path.read_bytes(), content_type=ctype, headers=headers)


def _static_version() -> str:
    """Версия статики = максимальный mtime файлов в webapp/static/.
    Нужна для cache-busting: Cloudflare кэширует .js/.css на edge,
    а версионный ?v= заставляет отдавать свежее после деплоя."""
    try:
        sd = WEBAPP_DIR / "static"
        return str(int(max(p.stat().st_mtime for p in sd.iterdir() if p.is_file())))
    except Exception:
        return "1"


async def serve_html(request: web.Request) -> web.Response:
    """Отдаёт HTML-страницы из папки webapp/"""
    filename = request.match_info.get("filename", "index.html")
    path = WEBAPP_DIR / filename
    if not path.exists() or not path.suffix == ".html":
        raise web.HTTPNotFound()
    content = path.read_text(encoding="utf-8")
    # cache-busting для /static/*.css|js — обходит edge-кэш Cloudflare
    ver = _static_version()
    content = content.replace('href="/static/', f'href="/static/__V__').replace(
        'src="/static/', f'src="/static/__V__')
    import re as _re
    content = _re.sub(r'/static/__V__([\w./-]+\.(?:css|js))',
                      rf'/static/\1?v={ver}', content)
    content = content.replace('/static/__V__', '/static/')  # прочие (не css/js)
    headers = {**cors_headers(), "Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
    return web.Response(text=content, content_type="text/html", charset="utf-8", headers=headers)


# ── API: Дашборд ────────────────────────────────────────────

async def api_parser_monitor(request: web.Request) -> web.Response:
    """GET /api/parser/monitor — полный мониторинг парсера."""
    data = await get_parser_monitor()
    return web.json_response(data, headers=cors_headers())


async def api_parser_refresh(request: web.Request) -> web.Response:
    """POST /api/parser/refresh — принудительно обновить все источники сейчас."""
    try:
        import main
        res = await main.force_refresh_all()
        return web.json_response({"ok": True, **res}, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_parser_refresh error: {e}")
        return web.json_response({"ok": False, "error": str(e)}, status=500, headers=cors_headers())


async def api_catalog(request: web.Request) -> web.Response:
    """GET /api/catalog — каталог: продукты (Категория→Бренд→Продукт→варианты)."""
    from parser_module import get_price_catalog
    q = request.query.get("q", "").strip().lower()
    cat = request.query.get("category", "").strip()
    data = await get_price_catalog(force=request.query.get("force") == "1")
    prods = data["catalog"]
    if cat:
        prods = [p for p in prods if p["category"] == cat]
    if q:
        prods = [p for p in prods
                 if q in p["product"].lower() or q in (p["brand"] or "").lower()
                 or any(q in v["full_name"].lower() for v in p["variants"])]
    return web.json_response({
        "total": data["total"], "products": data["products"], "suspicious": data["suspicious"],
        "categories": data["categories"], "brands": data["brands"],
        "catalog": prods[:int(request.query.get("limit", 400))], "matched": len(prods),
    }, headers=cors_headers())


CLIENT_CATS_FILE = Path(__file__).resolve().parent / "client_categories.json"


def _load_client_categories() -> list:
    try:
        import json as _json
        return _json.loads(CLIENT_CATS_FILE.read_text())["categories"]
    except Exception:
        from parser_module import CLIENT_CATEGORIES
        return sorted(CLIENT_CATEGORIES)


async def api_client_categories_get(request: web.Request) -> web.Response:
    """GET /api/client-categories — витрина клиента (публично, читает pricebot)."""
    return web.json_response({"categories": _load_client_categories()},
                             headers=cors_headers())


async def api_client_categories_post(request: web.Request) -> web.Response:
    """POST /api/client-categories — сохранить витрину (только из панели)."""
    try:
        body = await request.json()
        cats = [str(c).strip() for c in body.get("categories", []) if str(c).strip()]
        if not cats:
            return web.json_response({"ok": False, "error": "пустой список"},
                                     status=400, headers=cors_headers())
        import json as _json
        CLIENT_CATS_FILE.write_text(_json.dumps({"categories": sorted(set(cats))},
                                                ensure_ascii=False, indent=1))
        return web.json_response({"ok": True, "categories": sorted(set(cats))},
                                 headers=cors_headers())
    except Exception as e:
        return web.json_response({"ok": False, "error": str(e)}, status=500,
                                 headers=cors_headers())


PHOTOS_DIR = Path(__file__).resolve().parent / "product_photos"
PHOTO_BASE_URL = "https://sellbuybot.dieza.net/photos/"


async def api_product_photos(request: web.Request) -> web.Response:
    """GET /api/product-photos — {'бренд|позиция': url} для панели."""
    from database import get_product_photos
    photos = await get_product_photos()
    return web.json_response(
        {k: PHOTO_BASE_URL + v for k, v in photos.items()}, headers=cors_headers())


async def api_product_photo_upload(request: web.Request) -> web.Response:
    """POST /api/product-photo — multipart: file + brand/position/category."""
    from database import set_product_photo
    try:
        reader = await request.multipart()
        fields, blob, ext = {}, b'', '.jpg'
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == 'file':
                fname = (part.filename or '').lower()
                for e in ('.jpg', '.jpeg', '.png', '.webp'):
                    if fname.endswith(e):
                        ext = e
                blob = await part.read(decode=False)
            else:
                fields[part.name] = (await part.read()).decode('utf-8')

        brand = (fields.get('brand') or '').strip()
        position = (fields.get('position') or '').strip()
        category = (fields.get('category') or '').strip()
        color = (fields.get('color') or '').strip()
        if not brand or not position or not blob:
            return web.json_response({'ok': False, 'error': 'нет файла или позиции'},
                                     status=400, headers=cors_headers())
        if len(blob) > 8 * 1024 * 1024:
            return web.json_response({'ok': False, 'error': 'файл больше 8 МБ'},
                                     status=400, headers=cors_headers())

        PHOTOS_DIR.mkdir(exist_ok=True)
        digest = hashlib.md5(f"{brand}|{position}|{color}".encode()).hexdigest()[:16]
        filename = f"{digest}{ext}"
        (PHOTOS_DIR / filename).write_bytes(blob)
        await set_product_photo(brand, position, category, filename, color)
        return web.json_response({'ok': True, 'url': PHOTO_BASE_URL + filename},
                                 headers=cors_headers())
    except Exception as e:
        logger.error(f"api_product_photo_upload: {e}")
        return web.json_response({'ok': False, 'error': str(e)}, status=500,
                                 headers=cors_headers())


async def api_product_photo_delete(request: web.Request) -> web.Response:
    """DELETE /api/product-photo?brand=…&position=… — убрать фото у позиции."""
    from database import delete_product_photo
    brand = request.query.get('brand', '').strip()
    position = request.query.get('position', '').strip()
    color = request.query.get('color', '').strip()
    fname = await delete_product_photo(brand, position, color)
    if fname:
        try:
            (PHOTOS_DIR / fname).unlink(missing_ok=True)
        except Exception:
            pass
    return web.json_response({'ok': True}, headers=cors_headers())


async def serve_photo(request: web.Request) -> web.Response:
    """GET /photos/{filename} — отдаёт фото товара (публично: его тянет Telegram)."""
    name = request.match_info.get('filename', '')
    path = (PHOTOS_DIR / name).resolve()
    if PHOTOS_DIR.resolve() not in path.parents or not path.is_file():
        raise web.HTTPNotFound()
    ctype = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png',
             '.webp': 'image/webp'}.get(path.suffix.lower(), 'application/octet-stream')
    return web.Response(body=path.read_bytes(), content_type=ctype,
                        headers={'Cache-Control': 'public, max-age=86400'})


async def api_price_override(request: web.Request) -> web.Response:
    """POST /api/price-override — ручная закупка и/или наценка на позицию.
    {brand, position, buy_price?, markup?}. Пустые значения снимают правку.
    """
    from database import set_price_override, delete_price_override
    try:
        d = await request.json()
        brand = (d.get('brand') or '').strip()
        position = (d.get('position') or '').strip()
        if not brand or not position:
            return web.json_response({'ok': False, 'error': 'нет позиции'},
                                     status=400, headers=cors_headers())
        buy = d.get('buy_price')
        markup = d.get('markup')
        buy_i = int(buy) if str(buy or '').strip() not in ('', 'None') else 0
        markup_i = int(markup) if str(markup or '').strip() not in ('', 'None') else None
        if not buy_i and markup_i is None:
            await delete_price_override(brand, position)
            return web.json_response({'ok': True, 'cleared': True}, headers=cors_headers())
        await set_price_override(brand, position, buy_i, markup_i,
                                 author=request.get('auth_uid', 0))
        return web.json_response({'ok': True}, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_price_override: {e}")
        return web.json_response({'ok': False, 'error': str(e)}, status=500,
                                 headers=cors_headers())


async def api_master_prices(request: web.Request) -> web.Response:
    """GET /api/master-prices — сырьё: что сегодня прислали поставщики.
    Каждая строка — предложение конкретного поставщика по конкретному товару.
    """
    from database import get_parser_items
    from parser_module import price_is_valid, _clean_display
    q = (request.query.get("q") or "").strip().lower()
    cat = (request.query.get("category") or "").strip()
    sup = (request.query.get("supplier") or "").strip()
    only_today = request.query.get("all") != "1"

    items = await get_parser_items()
    rows, suppliers, cats = [], {}, {}
    for it in items:
        name = it.get("full_name") or ""
        category = it.get("category") or ""
        supplier = it.get("supplier") or ""
        fresh = price_is_valid(it.get("updated_at"))
        suppliers[supplier] = suppliers.get(supplier, 0) + (1 if fresh else 0)
        cats[category] = cats.get(category, 0) + (1 if fresh else 0)
        if only_today and not fresh:
            continue
        if cat and category != cat:
            continue
        if sup and supplier != sup:
            continue
        if q and q not in name.lower():
            continue
        rows.append({
            "name": _clean_display(name), "raw": name, "brand": it.get("brand") or "",
            "category": category, "supplier": supplier,
            "price": it.get("supplier_price") or 0,
            "time": str(it.get("updated_at") or "")[11:16],
            "fresh": fresh,
        })
    rows.sort(key=lambda r: (r["category"], r["name"], r["price"]))
    return web.json_response({
        "total": len(rows),
        "rows": rows[:int(request.query.get("limit", 1000))],
        "suppliers": [{"name": k, "count": v} for k, v in
                      sorted(suppliers.items(), key=lambda x: -x[1]) if k],
        "categories": [{"name": k, "count": v} for k, v in
                       sorted(cats.items(), key=lambda x: -x[1]) if k],
    }, headers=cors_headers())


async def api_me(request: web.Request) -> web.Response:
    """GET /api/me — кто я и что мне доступно (для навигации панели)."""
    return web.json_response({"uid": request.get("auth_uid", 0),
                              "role": request.get("role", "none")},
                             headers=cors_headers())


async def api_price_window(request: web.Request) -> web.Response:
    """GET /api/price-window — состояние торгового окна цен (10:00–20:00)."""
    from parser_module import price_window_state, PRICE_DAY_START, PRICE_DAY_END
    ok, msg = price_window_state()
    return web.json_response({'open': ok, 'message': msg,
                              'start': PRICE_DAY_START, 'end': PRICE_DAY_END},
                             headers=cors_headers())


async def api_dict(request: web.Request) -> web.Response:
    """GET /api/dict — словарь распознавания (бренды → категории → продукты)."""
    try:
        from dictionaries import BRANDS
        out = []
        for bname, bdata in BRANDS.items():
            prods = []
            cats = set()
            for pname, pdata in bdata.get("products", {}).items():
                c = pdata.get("category", "")
                if c:
                    cats.add(c)
                prods.append({"name": pname, "category": c,
                              "aliases": pdata.get("aliases", [])[:6]})
            out.append({"brand": bname, "categories": sorted(cats),
                        "products": sorted(prods, key=lambda x: x["name"]),
                        "product_count": len(prods)})
        out.sort(key=lambda x: x["brand"])
        return web.json_response({"brands": out}, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_dict error: {e}")
        return web.json_response({"brands": [], "error": str(e)}, headers=cors_headers())


async def api_parser_suspicious(request: web.Request) -> web.Response:
    """GET /api/parser/suspicious — спорные позиции, не попавшие в прайс."""
    from database import get_suspicious_items
    items = await get_suspicious_items()
    return web.json_response(items, headers=cors_headers())


async def api_parser_suspicious_delete(request: web.Request) -> web.Response:
    """DELETE /api/parser/suspicious/{id}"""
    from database import delete_suspicious_item
    await delete_suspicious_item(int(request.match_info["id"]))
    return web.json_response({"ok": True}, headers=cors_headers())


async def api_parser_refresh_one(request: web.Request) -> web.Response:
    """POST /api/parser/refresh/{chat_id} — обновить один источник сейчас."""
    try:
        import main
        chat_id = int(request.match_info["chat_id"])
        res = await main.force_refresh_one(chat_id)
        return web.json_response(res, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_parser_refresh_one error: {e}")
        return web.json_response({"ok": False, "error": str(e)}, status=500, headers=cors_headers())


async def api_dashboard(request: web.Request) -> web.Response:
    """GET /api/dashboard — сводка для главной страницы."""
    uid = request.get("auth_uid", 0)
    summary = await get_dashboard_summary()
    try:
        radar = await get_radar_settings(uid) or {}
        autopost = await get_autopost_settings(uid) or {}
        summary["radar_status"] = radar.get("status", "stopped")
        summary["autopost_status"] = autopost.get("status", "stopped")
    except Exception:
        summary["radar_status"] = summary["autopost_status"] = "unknown"
    try:
        summary["parser"] = await get_parser_stats_v2()
    except Exception:
        summary["parser"] = {}
    summary["user_id"] = uid
    return web.json_response(summary, headers=cors_headers())


# ── API: Категории ──────────────────────────────────────────

async def api_categories(request: web.Request) -> web.Response:
    """GET /api/categories — дерево категорий"""
    cats = await get_categories_tree()
    approved = [c for c in cats if c.get("approved")]
    return web.json_response(approved, headers=cors_headers())


# ── API: Настройки радара ───────────────────────────────────

async def api_radar_settings(request: web.Request) -> web.Response:
    """GET /api/radar/{user_id}"""
    uid = int(request.match_info["user_id"])
    s = await get_radar_settings(uid)
    if not s:
        s = {"status": "active", "show_wtb": 1, "show_wts": 1,
             "show_spam": 0, "show_ads": 0, "show_other": 0, "categories": [],
             "exclude_categories": [], "include_brands": [], "exclude_brands": [],
             "plus_words": "", "minus_words": ""}
    return web.json_response(s, headers=cors_headers())


async def api_radar_save(request: web.Request) -> web.Response:
    """POST /api/radar/save — сохранение настроек из WebApp"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        if not user_id:
            return web.json_response({"error": "no user_id"}, status=400, headers=cors_headers())
        s = await get_radar_settings(user_id) or {}
        s["categories"] = data.get("include_categories", data.get("categories", s.get("categories", [])))
        s["exclude_categories"] = data.get("exclude_categories", s.get("exclude_categories", []))
        s["include_brands"] = data.get("include_brands", s.get("include_brands", []))
        s["exclude_brands"] = data.get("exclude_brands", s.get("exclude_brands", []))
        s["plus_words"] = data.get("plus_words", s.get("plus_words", ""))
        s["minus_words"] = data.get("minus_words", s.get("minus_words", ""))
        s["show_wtb"] = data.get("show_wtb", s.get("show_wtb", 1))
        s["show_wts"] = data.get("show_wts", s.get("show_wts", 1))
        s.setdefault("show_spam", 0)
        s.setdefault("show_ads", 0)
        s["show_other"] = data.get("show_other", s.get("show_other", 0))
        s["status"] = data.get("status", "active")
        s["active_preset_ids"] = data.get("active_preset_ids", s.get("active_preset_ids", []))
        s["monitor_chats"] = data.get("monitor_chats", s.get("monitor_chats", []))
        await save_radar_settings(user_id, s)
        # Send updated reply keyboard to user via bot
        if _bot:
            try:
                from bot import radar_menu_kb
                status = s.get("status", "stopped")
                wtb_txt = "вкл" if s.get("show_wtb") else "выкл"
                wts_txt = "вкл" if s.get("show_wts") else "выкл"
                other_txt = "вкл" if s.get("show_other") else "выкл"
                if status == "active":
                    msg = (f"✅ <b>Фильтры сохранены, радар запущен!</b>\n"
                           f"🟢 Спрос: {wtb_txt} · 🔵 Предложения: {wts_txt} · ❔ Прочее: {other_txt}")
                else:
                    msg = (f"💾 <b>Фильтры сохранены</b> (радар остановлен)\n"
                           f"🟢 Спрос: {wtb_txt} · 🔵 Предложения: {wts_txt} · ❔ Прочее: {other_txt}")
                await _bot.send_message(
                    user_id, msg,
                    reply_markup=radar_menu_kb(
                        uid=user_id,
                        status=status,
                        show_wtb=int(s.get("show_wtb", 1)),
                        show_wts=int(s.get("show_wts", 1)),
                        show_spam=int(s.get("show_spam", 0)),
                        show_ignored=int(s.get("show_ignored", 0)),
                    ),
                    parse_mode="HTML",
                )
            except Exception as e:
                logger.error(f"Failed to send keyboard update: {e}")
        return web.json_response({"ok": True, "status": s["status"]}, headers=cors_headers())
    except Exception as e:
        logger.error(f"Radar save error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


# ── API: Фильтр-пресеты ─────────────────────────────────────

async def api_presets_list(request: web.Request) -> web.Response:
    """GET /api/radar/presets/{user_id}"""
    uid = int(request.match_info["user_id"])
    presets = await get_filter_presets(uid)
    return web.json_response(presets, headers=cors_headers())


async def api_presets_save(request: web.Request) -> web.Response:
    """POST /api/radar/presets"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        name = data.get("name", "").strip()
        if not user_id or not name:
            return web.json_response({"error": "user_id and name required"}, status=400, headers=cors_headers())
        preset_data = {k: v for k, v in data.items() if k not in ("user_id", "name")}
        pid = await save_filter_preset(user_id, name, preset_data)
        return web.json_response({"ok": True, "id": pid}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_presets_delete(request: web.Request) -> web.Response:
    """DELETE /api/radar/presets/{id}?user_id=..."""
    try:
        preset_id = int(request.match_info["id"])
        user_id = int(request.rel_url.query.get("user_id", 0))
        if not user_id:
            return web.json_response({"error": "user_id required"}, status=400, headers=cors_headers())
        await delete_filter_preset(user_id, preset_id)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


# ── API: Настройки автопостинга ─────────────────────────────

async def api_autopost_settings(request: web.Request) -> web.Response:
    """GET /api/autopost/{user_id}"""
    uid = int(request.match_info["user_id"])
    s = await get_autopost_settings(uid)
    if not s:
        s = {"status": "stopped", "interval_min": 30, "chats": [], "categories": []}
    return web.json_response(s, headers=cors_headers())


async def api_autopost_preview(request: web.Request) -> web.Response:
    """GET /api/autopost/{user_id}/preview"""
    uid = int(request.match_info["user_id"])
    s = await get_autopost_settings(uid)
    if not s:
        s = {"status": "stopped", "interval_min": 30, "chats": [], "categories": []}
        
    pricelist = await get_pricelist(uid)
    cat_filter = s.get("categories", [])
    if cat_filter:
        pricelist = [p for p in pricelist if p.get("category_id") in cat_filter]
        
    if not pricelist:
        return web.json_response({"text": "Прайс-лист пуст или нет товаров в выбранных категориях.", "next_time": "—"}, headers=cors_headers())
        
    from main import _format_autopost
    post_text = _format_autopost(pricelist)
    
    from datetime import datetime, timedelta
    last_sent_raw = s.get("last_sent_at", "")
    next_time = "—"
    if last_sent_raw and s.get("status") == "active":
        try:
            last_sent = datetime.fromisoformat(last_sent_raw)
            interval_min = max(s.get("interval_min", 30), 30)
            next_t = last_sent + timedelta(minutes=interval_min)
            now = datetime.now()
            if next_t > now:
                mins = int((next_t - now).total_seconds() / 60)
                next_time = f"через {mins} мин."
            else:
                next_time = "В ожидании публикации"
        except Exception:
            pass
            
    return web.json_response({"text": post_text, "next_time": next_time}, headers=cors_headers())

# ── API: Настройки автоответчика ────────────────────────────

async def api_autoreply_settings(request: web.Request) -> web.Response:
    """GET /api/autoreply/{user_id}"""
    uid = int(request.match_info["user_id"])
    s = await get_autoreply_settings(uid)
    if not s:
        s = {"enabled": 0, "rules": "[]"}
    try:
        s["rules"] = json.loads(s["rules"]) if isinstance(s["rules"], str) else s["rules"]
    except Exception:
        s["rules"] = []
    return web.json_response(s, headers=cors_headers())


# ── API: Прайс-лист ─────────────────────────────────────────

async def api_pricelist(request: web.Request) -> web.Response:
    """GET /api/pricelist/{user_id}"""
    uid = int(request.match_info["user_id"])
    items = await get_pricelist(uid)
    return web.json_response(items, headers=cors_headers())


# ── API: Шаблоны ────────────────────────────────────────────

async def api_templates_list(request: web.Request) -> web.Response:
    """GET /api/templates/{user_id}"""
    uid = int(request.match_info["user_id"])
    items = await get_templates(uid)
    return web.json_response(items, headers=cors_headers())


async def api_templates_add(request: web.Request) -> web.Response:
    """POST /api/templates/add"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        name = data.get("name", "").strip()
        text = data.get("text", "").strip()
        if not user_id or not text:
            return web.json_response({"error": "user_id and text required"}, status=400, headers=cors_headers())
        tid = await add_template(user_id, name or text[:30], text)
        return web.json_response({"ok": True, "id": tid}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_templates_update(request: web.Request) -> web.Response:
    """POST /api/templates/update"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        tpl_id = int(data.get("id", 0))
        name = data.get("name", "").strip()
        text = data.get("text", "").strip()
        if not user_id or not tpl_id or not text:
            return web.json_response({"error": "user_id, id, text required"}, status=400, headers=cors_headers())
        await update_template(user_id, tpl_id, name or text[:30], text)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_templates_delete(request: web.Request) -> web.Response:
    """DELETE /api/templates/{id}?user_id=..."""
    try:
        tpl_id = int(request.match_info["id"])
        user_id = int(request.rel_url.query.get("user_id", 0))
        if not user_id:
            return web.json_response({"error": "user_id required"}, status=400, headers=cors_headers())
        await delete_template(user_id, tpl_id)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


# ── API: Мониторируемые чаты ────────────────────────────────

async def api_monitored_chats(request: web.Request) -> web.Response:
    """GET /api/chats — одобренные чаты"""
    chats = await get_monitored_chats()
    return web.json_response(chats, headers=cors_headers())


# ── API: Аналитика ──────────────────────────────────────────

async def api_bot_usage(request: web.Request) -> web.Response:
    """Aggregate customer activity from the price bot; panel auth is required."""
    try:
        days = int(request.query.get("days", "30"))
    except (TypeError, ValueError):
        return web.json_response({"error": "days must be a number"}, status=400)
    if days not in (1, 7, 14, 30, 90):
        return web.json_response({"error": "unsupported period"}, status=400)
    try:
        data = await asyncio.to_thread(read_bot_usage, days)
        return web.json_response(data, headers=cors_headers())
    except Exception:
        logger.exception("Could not read price bot usage")
        return web.json_response({"error": "statistics unavailable"}, status=503,
                                 headers=cors_headers())


async def api_bot_customers(request: web.Request) -> web.Response:
    if request.get("role") != "admin":
        raise web.HTTPForbidden(text="История покупателей доступна только владельцу")
    try:
        days = int(request.query.get("days", "30"))
    except (TypeError, ValueError):
        raise web.HTTPBadRequest(text="Неверный период")
    if days not in (7, 14, 30, 90):
        raise web.HTTPBadRequest(text="Неверный период")
    try:
        return web.json_response(await asyncio.to_thread(read_customer_registry, days),
                                 headers=cors_headers())
    except Exception:
        logger.exception("Could not read customer registry")
        raise web.HTTPServiceUnavailable(text="История покупателей недоступна")


async def api_novelty_candidates(request: web.Request) -> web.Response:
    if request.get("role") != "admin":
        raise web.HTTPForbidden(text="Проверка новинок доступна только владельцу")
    try:
        data = await asyncio.to_thread(read_iphone_candidates, _routing.catalog_positions())
        return web.json_response(data, headers=cors_headers())
    except Exception:
        logger.exception("Could not check supplier model candidates")
        raise web.HTTPServiceUnavailable(text="Проверка новинок недоступна")


async def api_analytics(request: web.Request) -> web.Response:
    """GET /api/analytics?category_id=0&brand=&product=&days=30"""
    try:
        category_id = int(request.rel_url.query.get("category_id", 0))
        brand = request.rel_url.query.get("brand", "")
        product = request.rel_url.query.get("product", "")
        days = int(request.rel_url.query.get("days", 30))
        days = min(max(days, 1), 30)

        price_stats = await get_analytics_price_stats(category_id, brand, product, days)
        timeline = await get_analytics_timeline("no_spam", category_id, days)
        general_stats = await get_stats()
        top_cats = await get_analytics_categories_stats(days)

        timeline_by_day: dict = {}
        for entry in timeline:
            day = entry["day"]
            if day not in timeline_by_day:
                timeline_by_day[day] = {"day": day, "wtb": 0, "wts": 0, "other": 0}
            mt = entry["msg_type"]
            if mt in ("wtb", "wts"):
                timeline_by_day[day][mt] += entry["cnt"]
            else:
                timeline_by_day[day]["other"] += entry["cnt"]

        result = {
            "price_stats": price_stats,
            "general": general_stats,
            "timeline": list(timeline_by_day.values()),
            "top_categories": top_cats,
            "days": days,
        }
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_demand(request: web.Request) -> web.Response:
    """GET /api/analytics/demand?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_demand(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics demand API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_supply(request: web.Request) -> web.Response:
    """GET /api/analytics/supply?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_supply(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics supply API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_margin(request: web.Request) -> web.Response:
    """GET /api/analytics/margin?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_margin(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics margin API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_service(request: web.Request) -> web.Response:
    """GET /api/analytics/service?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_service(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics service API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_search(request: web.Request) -> web.Response:
    """GET /api/analytics/search?q=...&mode=demand|supply&days=30"""
    try:
        q = request.rel_url.query.get("q", "").strip()
        mode = request.rel_url.query.get("mode", "demand")
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        if len(q) < 2:
            return web.json_response({"mode": mode, "empty": True}, headers=cors_headers())
        if mode == "supply":
            results = await search_supply_prices(q, days)
            return web.json_response({"mode": "supply", "results": results}, headers=cors_headers())
        else:
            data = await search_demand_counts(q)
            return web.json_response({"mode": "demand", **data}, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics search API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_demand_position_detail(request: web.Request) -> web.Response:
    """GET /api/analytics/demand/detail?brand=...&product=...&model=...&days=30"""
    try:
        brand = request.rel_url.query.get("brand", "")
        product = request.rel_url.query.get("product", "")
        model = request.rel_url.query.get("model", "")
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_demand_position_detail(brand, product, model, days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_demand_paged(request: web.Request) -> web.Response:
    """GET /api/analytics/demand/paged?days=30&exclude=Крипта,Bitcoin&offset=0&limit=20"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        offset = max(int(request.rel_url.query.get("offset", 0)), 0)
        limit = min(max(int(request.rel_url.query.get("limit", 20)), 1), 50)
        exclude_raw = request.rel_url.query.get("exclude", "")
        exclude = [b.strip() for b in exclude_raw.split(",") if b.strip()] if exclude_raw else []
        data = await get_analytics_demand_paged(days, offset, limit, exclude)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_demand_top_brands(request: web.Request) -> web.Response:
    """GET /api/analytics/demand/brands?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_demand_top_brands(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_supply_sellers(request: web.Request) -> web.Response:
    """GET /api/analytics/supply/sellers?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_supply_sellers(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_service_categories(request: web.Request) -> web.Response:
    """GET /api/analytics/service/categories?days=30&cat=Ремонт"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        cat = request.rel_url.query.get("cat", "")
        data = await get_analytics_service_categories(days, cat)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_overview_v2(request: web.Request) -> web.Response:
    """GET /api/analytics/overview/v2?days=30"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        data = await get_analytics_overview_v2(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_search_autocomplete(request: web.Request) -> web.Response:
    """GET /api/analytics/search/autocomplete?q=...&type=wtb&limit=8"""
    try:
        q = request.rel_url.query.get("q", "").strip()
        msg_type = request.rel_url.query.get("type", "wtb")
        limit = min(max(int(request.rel_url.query.get("limit", 8)), 1), 15)
        if len(q) < 2:
            return web.json_response([], headers=cors_headers())
        data = await search_autocomplete(q, msg_type, limit)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_popular(request: web.Request) -> web.Response:
    """GET /api/analytics/popular?type=wtb|wts&days=30&limit=15"""
    try:
        msg_type = request.rel_url.query.get("type", "wtb")
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 30)
        limit = min(max(int(request.rel_url.query.get("limit", 15)), 1), 30)
        positions = await get_popular_positions(msg_type, days, limit)
        return web.json_response(positions, headers=cors_headers())
    except Exception as e:
        logger.error(f"Analytics popular API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


# ── API: Связки автоответа ──────────────────────────────────

async def api_rules_list(request: web.Request) -> web.Response:
    """GET /api/rules/{user_id}"""
    uid = int(request.match_info["user_id"])
    rules = await get_autoreply_rules(uid)
    return web.json_response(rules, headers=cors_headers())


async def api_rules_save(request: web.Request) -> web.Response:
    """POST /api/rules/save  {user_id, preset_id, template_id}"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        preset_id = int(data.get("preset_id", 0))
        template_id = int(data.get("template_id", 0))
        if not user_id or not preset_id or not template_id:
            return web.json_response({"error": "user_id, preset_id, template_id required"},
                                     status=400, headers=cors_headers())
        rid = await save_autoreply_rule(user_id, preset_id, template_id)
        return web.json_response({"ok": True, "id": rid}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_rules_delete(request: web.Request) -> web.Response:
    """DELETE /api/rules/{id}?user_id=..."""
    try:
        rule_id = int(request.match_info["id"])
        user_id = int(request.rel_url.query.get("user_id", 0))
        if not user_id:
            return web.json_response({"error": "user_id required"}, status=400, headers=cors_headers())
        await delete_autoreply_rule(user_id, rule_id)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_rules_toggle(request: web.Request) -> web.Response:
    """POST /api/rules/toggle  {user_id, rule_id, enabled}"""
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        rule_id = int(data.get("rule_id", 0))
        enabled = int(bool(data.get("enabled", 1)))
        if not user_id or not rule_id:
            return web.json_response({"error": "user_id, rule_id required"}, status=400, headers=cors_headers())
        await toggle_autoreply_rule(user_id, rule_id, enabled)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_predefined_chats(request: web.Request) -> web.Response:
    """GET /api/predefined_chats — список предопределённых чатов для мониторинга"""
    return web.json_response(PREDEFINED_CHATS, headers=cors_headers())


# ── API: Авторизация Telethon ────────────────────────────────

def _get_main_userbot():
    """Живой Pyrogram-клиент главного юзербота из работающего процесса.
    main.py запущен как скрипт → его модуль называется __main__, а
    `import main` дал бы ВТОРУЮ, незапущенную копию."""
    import sys
    for name in ('__main__', 'main'):
        m = sys.modules.get(name)
        ub = getattr(m, 'userbot', None) if m else None
        if ub is not None and getattr(ub, 'me', None):
            return ub
    return None


async def _main_userbot_id():
    """ID аккаунта главного юзербота (sellbuy_session) — он авторизован
    один раз при настройке системы и живёт в основном процессе."""
    try:
        ub = _get_main_userbot()
        return ub.me.id if ub else None
    except Exception:
        return None


class _MainUserbotSender:
    """Отправка через главный юзербот (Pyrogram) интерфейсом Telethon-клиента.
    Позволяет владельцу главной сессии слать запросы ОТ СВОЕГО имени без
    повторной авторизации: его аккаунт уже подключён как sellbuy_session."""

    def __init__(self, ub):
        self._ub = ub

    async def send_message(self, chat, text):
        c = chat
        if isinstance(c, str) and c.lstrip('-').isdigit():
            c = int(c)
        await self._ub.send_message(c, text)

    async def disconnect(self):
        pass  # главный юзербот не отключаем — он нужен парсеру


async def _fallback_sender_uid(user_id: int):
    """Для админа: uid живой Telethon-сессии (юзербота), если своей нет.
    Админ работает с нескольких аккаунтов — отправка не должна требовать
    /auth на каждом; шлём через уже подключённый юзербот."""
    import sessions as user_sessions
    from config import ADMIN_IDS
    if user_id not in ADMIN_IDS:
        return None
    import os, re as _re
    sess_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sessions')
    try:
        names = sorted(os.listdir(sess_dir))
    except Exception:
        return None
    for name in names:
        m = _re.fullmatch(r'user_(\d+)\.session', name)
        if not m:
            continue
        cand = int(m.group(1))
        if cand != user_id and await user_sessions.is_authorised(cand):
            return cand
    return None


async def api_auth_status(request: web.Request) -> web.Response:
    """GET /api/auth/status/{user_id}"""
    import sessions as user_sessions
    uid = int(request.match_info["user_id"])
    authorised = await user_sessions.is_authorised(uid)
    if not authorised and uid == await _main_userbot_id():
        authorised = True   # владелец главной сессии авторизован всегда
    fallback = None
    if not authorised:
        fallback = await _fallback_sender_uid(uid)
    return web.json_response({"authorised": authorised, "fallback": bool(fallback)},
                             headers=cors_headers())


async def api_auth_start(request: web.Request) -> web.Response:
    """POST /api/auth/start  {user_id, phone}"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        phone = str(data.get("phone", "")).strip()
        if not uid or not phone:
            return web.json_response({"error": "user_id and phone required"}, status=400, headers=cors_headers())
        result = await user_sessions.start_auth(uid, phone)
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_start error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_auth_code(request: web.Request) -> web.Response:
    """POST /api/auth/code  {user_id, code}"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        code = str(data.get("code", "")).strip()
        if not uid or not code:
            return web.json_response({"error": "user_id and code required"}, status=400, headers=cors_headers())
        result = await user_sessions.complete_auth(uid, code)
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_code error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_auth_2fa(request: web.Request) -> web.Response:
    """POST /api/auth/2fa  {user_id, password}"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        password = str(data.get("password", ""))
        if not uid or not password:
            return web.json_response({"error": "user_id and password required"}, status=400, headers=cors_headers())
        result = await user_sessions.complete_auth_2fa(uid, password)
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_2fa error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_auth_logout(request: web.Request) -> web.Response:
    """POST /api/auth/logout  {user_id}"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        if not uid:
            return web.json_response({"error": "user_id required"}, status=400, headers=cors_headers())
        await user_sessions.revoke_session(uid)
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_logout error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_auth_qr_start(request: web.Request) -> web.Response:
    """POST /api/auth/qr/start  {user_id} — начать QR-вход"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        if not uid:
            return web.json_response({"error": "user_id required"}, status=400, headers=cors_headers())
        result = await user_sessions.start_qr_auth(uid)
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_qr_start error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_auth_qr_status(request: web.Request) -> web.Response:
    """GET /api/auth/qr/status/{user_id} — статус QR-входа (поллинг)"""
    import sessions as user_sessions
    uid = int(request.match_info["user_id"])
    result = await user_sessions.qr_status(uid)
    return web.json_response(result, headers=cors_headers())


async def api_auth_qr_image(request: web.Request) -> web.Response:
    """GET /api/auth/qr/image/{user_id} — SVG с текущим QR-токеном"""
    import sessions as user_sessions
    uid = int(request.match_info["user_id"])
    entry = getattr(user_sessions, "_pending_qr", {}).get(uid)
    if not entry or entry.get("status") != "waiting":
        raise web.HTTPNotFound()
    import io
    import qrcode as qrlib
    import qrcode.image.svg as qrsvg
    img = qrlib.make(entry["url"], image_factory=qrsvg.SvgPathImage, box_size=12, border=1)
    buf = io.BytesIO()
    img.save(buf)
    return web.Response(body=buf.getvalue(), content_type="image/svg+xml",
                        headers={**cors_headers(), "Cache-Control": "no-store"})


async def api_auth_qr_2fa(request: web.Request) -> web.Response:
    """POST /api/auth/qr/2fa  {user_id, password} — облачный пароль после скана"""
    import sessions as user_sessions
    try:
        data = await request.json()
        uid = int(data.get("user_id", 0))
        password = str(data.get("password", ""))
        if not uid or not password:
            return web.json_response({"error": "user_id and password required"}, status=400, headers=cors_headers())
        result = await user_sessions.qr_2fa(uid, password)
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"api_auth_qr_2fa error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


# ── Parser API ─────────────────────────────────────────────

async def api_parser_sources_get(request: web.Request) -> web.Response:
    """GET /api/parser/sources"""
    from database import get_parser_sources
    sources = await get_parser_sources()
    return web.json_response(sources, headers=cors_headers())


async def api_parser_sources_add(request: web.Request) -> web.Response:
    """POST /api/parser/sources  {chat_id, chat_title, chat_username, source_type}"""
    from database import add_parser_source
    data = await request.json()
    chat_id = int(data.get('chat_id', 0))
    chat_title = data.get('chat_title', '')
    chat_username = data.get('chat_username', '')
    source_type = data.get('source_type', 'new')
    if not chat_id:
        return web.json_response({'ok': False, 'error': 'chat_id required'}, status=400, headers=cors_headers())
    ok = await add_parser_source(chat_id, chat_title, chat_username, source_type)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_source_filter_get(request: web.Request) -> web.Response:
    """GET /api/parser/sources/{chat_id}/filter"""
    from database import get_parser_sources
    import json as _json
    chat_id = int(request.match_info['chat_id'])
    sources = await get_parser_sources()
    src = next((s for s in sources if s['chat_id'] == chat_id), None)
    if not src:
        return web.json_response({'ok': False, 'error': 'not found'}, status=404, headers=cors_headers())
    return web.json_response({
        'filter_brands': _json.loads(src.get('filter_brands') or '[]'),
        'filter_categories': _json.loads(src.get('filter_categories') or '[]'),
        'filter_keywords': src.get('filter_keywords') or '',
    }, headers=cors_headers())


async def api_source_filter_save(request: web.Request) -> web.Response:
    """POST /api/parser/sources/{chat_id}/filter  {filter_brands, filter_categories, filter_keywords}"""
    from database import update_source_filter
    chat_id = int(request.match_info['chat_id'])
    data = await request.json()
    ok = await update_source_filter(
        chat_id,
        data.get('filter_brands', []),
        data.get('filter_categories', []),
        data.get('filter_keywords', ''),
    )
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_source_links_get(request: web.Request) -> web.Response:
    """GET /api/parser/sources/{chat_id}/links"""
    from database import get_links_by_source
    chat_id = int(request.match_info['chat_id'])
    links = await get_links_by_source(chat_id, include_inactive=True)
    return web.json_response(links, headers=cors_headers())


async def api_source_links_add(request: web.Request) -> web.Response:
    """POST /api/parser/sources/{chat_id}/links  {url, label}"""
    import re as _re
    from database import add_link_to_source
    source_chat_id = int(request.match_info['chat_id'])
    data = await request.json()
    url = data.get('url', '').strip()
    label = data.get('label', '').strip()

    chat_id, msg_id = None, None
    # Private: t.me/c/CHATID/MSGID
    m = _re.search(r't\.me/c/(\d+)/(\d+)', url)
    if m:
        chat_id = -int("100" + m.group(1))
        msg_id = int(m.group(2))
    else:
        # Public: t.me/USERNAME/MSGID
        m2 = _re.search(r't\.me/([A-Za-z][A-Za-z0-9_]{2,})/(\d+)', url)
        if m2:
            username = m2.group(1)
            msg_id = int(m2.group(2))
            userbot = request.app.get('userbot')
            if userbot:
                try:
                    chat = await userbot.get_chat(username)
                    chat_id = chat.id
                except Exception as _e:
                    import logging as _log
                    _log.getLogger(__name__).error(f"get_chat({username}) failed: {_e}")
                    return web.json_response({'ok': False, 'error': f'get_chat error: {_e}'}, headers=cors_headers())
            else:
                return web.json_response({'ok': False, 'error': 'Userbot не доступен'}, headers=cors_headers())

    if not chat_id or not msg_id:
        return web.json_response({'ok': False, 'error': 'Неверный формат. Поддерживается: https://t.me/c/CHATID/MSGID или https://t.me/username/MSGID'}, headers=cors_headers())

    ok = await add_link_to_source(source_chat_id, chat_id, msg_id, label)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_sources_delete(request: web.Request) -> web.Response:
    """DELETE /api/parser/sources/{chat_id}"""
    from database import remove_parser_source
    chat_id = int(request.match_info['chat_id'])
    ok = await remove_parser_source(chat_id)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_sources_toggle(request: web.Request) -> web.Response:
    """POST /api/parser/sources/{chat_id}/toggle  {is_active}"""
    from database import toggle_parser_source
    chat_id = int(request.match_info['chat_id'])
    data = await request.json()
    ok = await toggle_parser_source(chat_id, int(data.get('is_active', 1)))
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_markup_get(request: web.Request) -> web.Response:
    """GET /api/parser/markup"""
    from database import get_parser_markup_rules
    rules = await get_parser_markup_rules()
    return web.json_response(rules, headers=cors_headers())


async def api_parser_markup_add(request: web.Request) -> web.Response:
    """POST /api/parser/markup"""
    from database import add_markup_rule
    data = await request.json()
    new_id = await add_markup_rule(
        data.get('rule_type', 'category'),
        data.get('key_name', ''),
        int(data.get('markup', 0)),
        int(data.get('price_min', 0)),
        int(data.get('price_max', 0)),
    )
    return web.json_response({'ok': bool(new_id), 'id': new_id}, headers=cors_headers())


async def api_parser_markup_delete(request: web.Request) -> web.Response:
    """DELETE /api/parser/markup/{rule_id}"""
    from database import delete_markup_rule
    rule_id = int(request.match_info['rule_id'])
    ok = await delete_markup_rule(rule_id)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_markup_clear(request: web.Request) -> web.Response:
    """DELETE /api/parser/markup — clear all markup rules"""
    from database import clear_parser_markup_rules
    ok = await clear_parser_markup_rules()
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_items_get(request: web.Request) -> web.Response:
    """GET /api/parser/items?category=&brand="""
    from database import get_parser_items
    category = request.rel_url.query.get('category', '')
    brand = request.rel_url.query.get('brand', '')
    items = await get_parser_items(category or None, brand or None)
    return web.json_response(items, headers=cors_headers())


async def api_parser_items_clear(request: web.Request) -> web.Response:
    """DELETE /api/parser/items"""
    from database import clear_parser_items
    ok = await clear_parser_items()
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_export_get(request: web.Request) -> web.Response:
    """GET /api/parser/export/{type}"""
    from database import get_export_settings
    from config import PARSER_MASTER_SHEET_ID, PARSER_TILDA_SHEET_ID, PARSER_AVITO_SHEET_ID, PARSER_MARKUP_SHEET_ID
    etype = request.match_info['type']
    settings = await get_export_settings(etype)
    # Fill default sheet IDs from config
    if not settings.get('sheet_id'):
        defaults = {
            'master': PARSER_MASTER_SHEET_ID,
            'tilda': PARSER_TILDA_SHEET_ID,
            'avito': PARSER_AVITO_SHEET_ID,
            'markup': PARSER_MARKUP_SHEET_ID,
        }
        settings['sheet_id'] = defaults.get(etype, '')
    return web.json_response(settings, headers=cors_headers())


async def api_parser_export_save(request: web.Request) -> web.Response:
    """POST /api/parser/export/{type}"""
    from database import save_export_settings
    etype = request.match_info['type']
    data = await request.json()
    ok = await save_export_settings(
        etype,
        data.get('sheet_id', ''),
        data.get('categories', []),
        data.get('brands', []),
        data.get('products', []),
        int(data.get('schedule_enabled', 0)),
        data.get('schedule_time', '10:00'),
    )
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_export_run(request: web.Request) -> web.Response:
    """POST /api/parser/export/{type}/run"""
    from parser_module import run_export
    etype = request.match_info['type']
    success, msg = await run_export(etype)
    return web.json_response({'ok': success, 'message': msg}, headers=cors_headers())


async def api_parser_export_clear_sheet(request: web.Request) -> web.Response:
    """DELETE /api/parser/export/{type}/sheet — clear Google Sheets without touching DB"""
    from parser_module import _sync_clear_sheet
    from config import GSHEETS_CREDS_FILE
    from google.oauth2.service_account import Credentials
    import os

    etype = request.match_info['type']
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass

    sheet_id = body.get('sheet_id', '')

    # Если sheet_id не передан — пробуем взять из настроек
    if not sheet_id:
        from database import get_export_settings
        settings = await get_export_settings(etype)
        sheet_id = settings.get('sheet_id', '')

    if not sheet_id:
        return web.json_response({'ok': False, 'message': 'Sheet ID не указан'}, headers=cors_headers())

    creds_file = GSHEETS_CREDS_FILE
    if not os.path.exists(creds_file):
        return web.json_response({'ok': False, 'message': f'Файл creds не найден: {creds_file}'}, headers=cors_headers())

    try:
        import asyncio
        creds = Credentials.from_service_account_file(
            creds_file,
            scopes=['https://www.googleapis.com/auth/spreadsheets']
        )
        loop = asyncio.get_event_loop()
        success, msg = await loop.run_in_executor(None, _sync_clear_sheet, sheet_id, creds)
        return web.json_response({'ok': success, 'message': msg}, headers=cors_headers())
    except Exception as e:
        return web.json_response({'ok': False, 'message': str(e)}, headers=cors_headers())


async def api_parser_stats(request: web.Request) -> web.Response:
    """GET /api/parser/stats — расширенная статистика парсера v2"""
    try:
        stats = await get_parser_stats_v2()
        return web.json_response(stats, headers=cors_headers())
    except Exception as e:
        logger.error(f"Parser stats error: {e}")
        return web.json_response({
            'total_items': 0, 'sources_active': 0, 'sources_inactive': 0,
            'last_update': None, 'items_with_price': 0, 'items_without_price': 0,
            'by_supplier': [], 'stale_sources_count': 0,
        }, headers=cors_headers())


# ── API: Аналитика v2 ───────────────────────────────────────────────────────────

async def api_overview_v2_new(request: web.Request) -> web.Response:
    """GET /api/analytics/v2/overview?days=30 — обзор рынка с дельтами"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 365)
        data = await get_marketplace_overview(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Overview v2 error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_velocity(request: web.Request) -> web.Response:
    """GET /api/analytics/velocity?days=30&limit=25 — 'горячие' позиции"""
    try:
        days  = min(max(int(request.rel_url.query.get("days",  30)), 1), 365)
        limit = min(max(int(request.rel_url.query.get("limit", 25)), 5), 100)
        data  = await get_analytics_velocity(days, limit)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Velocity API error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_chats(request: web.Request) -> web.Response:
    """GET /api/analytics/chats?days=30 — рейтинг чатов-источников"""
    try:
        days = min(max(int(request.rel_url.query.get("days", 30)), 1), 365)
        data = await get_analytics_chat_activity(days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Chats analytics error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_price_history(request: web.Request) -> web.Response:
    """GET /api/analytics/price-history?brand=Apple&product=iPhone&model=15+Pro&weeks=52"""
    try:
        brand   = request.rel_url.query.get("brand",   "").strip()
        product = request.rel_url.query.get("product", "").strip()
        model   = request.rel_url.query.get("model",   "").strip()
        weeks   = min(max(int(request.rel_url.query.get("weeks", 52)), 4), 260)
        if not brand or not product:
            return web.json_response({"error": "brand and product required"}, status=400, headers=cors_headers())
        data = await get_analytics_price_history(brand, product, model, weeks)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Price history error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_timeline_ext(request: web.Request) -> web.Response:
    """GET /api/analytics/timeline-extended?type=all|wtb|wts&days=30&weeks=52"""
    try:
        msg_type   = request.rel_url.query.get("type", "all")
        days_raw   = min(max(int(request.rel_url.query.get("days",  30)), 1), 90)
        weeks_total = min(max(int(request.rel_url.query.get("weeks", 52)), 4), 260)
        data = await get_analytics_timeline_extended(msg_type, days_raw, weeks_total)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Timeline extended error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_analytics_price_stats_v2(request: web.Request) -> web.Response:
    """GET /api/analytics/price-stats-v2?category_id=0&brand=&product=&days=30
    Возвращает min/avg/max/median/p10/p90/count/no_price_count
    """
    try:
        category_id = int(request.rel_url.query.get("category_id", 0))
        brand       = request.rel_url.query.get("brand",   "")
        product     = request.rel_url.query.get("product", "")
        days        = min(max(int(request.rel_url.query.get("days", 30)), 1), 365)
        data = await get_analytics_price_stats_v2(category_id, brand, product, days)
        return web.json_response(data, headers=cors_headers())
    except Exception as e:
        logger.error(f"Price stats v2 error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_admin_aggregate(request: web.Request) -> web.Response:
    """POST /api/admin/aggregate — принудительная агрегация (#4).
    Собирает listings_daily_agg из ВСЕХ существующих данных (cutoff_days=0).
    """
    try:
        body = {}
        try:
            body = await request.json()
        except Exception:
            pass
        cutoff_days = int(body.get("cutoff_days", 0))
        await aggregate_old_listings(cutoff_days=cutoff_days)
        return web.json_response({"ok": True, "message": f"Агрегация выполнена (cutoff={cutoff_days}d)"}, headers=cors_headers())
    except Exception as e:
        logger.error(f"Admin aggregate error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_supply_prices(request: web.Request) -> web.Response:
    """GET /api/analytics/supply-prices?brand=&product=&model=&days=30
    #12: WTS-цены для конкретной позиции — используется в drawer спроса.
    """
    from database import get_analytics_supply
    try:
        brand   = request.rel_url.query.get("brand", "")
        product = request.rel_url.query.get("product", "")
        model   = request.rel_url.query.get("model", "")
        days    = min(max(int(request.rel_url.query.get("days", 30)), 1), 90)
        import aiosqlite
        from datetime import datetime, timedelta
        DB = "database.db"
        since = (datetime.now() - timedelta(days=days)).isoformat()
        async with aiosqlite.connect(DB) as db:
            cursor = await db.execute("""
                SELECT
                    COUNT(*) AS cnt,
                    COUNT(DISTINCT sender_id) AS sellers,
                    MIN(CASE WHEN price>0 THEN price ELSE NULL END) AS min_price,
                    AVG(CASE WHEN price>0 THEN price ELSE NULL END) AS avg_price,
                    MAX(CASE WHEN price>0 THEN price ELSE NULL END) AS max_price,
                    COUNT(CASE WHEN price>0 THEN 1 END) AS price_cnt
                FROM listings
                WHERE msg_type='wts' AND is_spam=0 AND created_at>?
                  AND LOWER(brand)=LOWER(?) AND LOWER(product)=LOWER(?)
                  AND (? = '' OR LOWER(model)=LOWER(?))
            """, (since, brand, product, model, model))
            r = await cursor.fetchone()
        result = {
            "supply_count": r[0] or 0,
            "sellers": r[1] or 0,
            "min_price": round(r[2]) if r[2] else None,
            "avg_price": round(r[3]) if r[3] else None,
            "max_price": round(r[4]) if r[4] else None,
            "with_price": r[5] or 0,
        }
        return web.json_response(result, headers=cors_headers())
    except Exception as e:
        logger.error(f"Supply prices error: {e}")
        return web.json_response({"error": str(e)}, status=500, headers=cors_headers())


async def api_parser_sources_bulk_toggle(request: web.Request) -> web.Response:
    """POST /api/parser/sources/bulk_toggle  { active_ids: [123, 456] }"""
    try:
        data = await request.json()
        active_ids = data.get('active_ids', [])
        from database import bulk_update_parser_sources_activity
        await bulk_update_parser_sources_activity(active_ids)
        return web.json_response({'status': 'ok'}, headers=cors_headers())
    except Exception as e:
        logger.error(f"Bulk toggle error: {e}")
        return web.json_response({'status': 'error', 'error': str(e)}, status=500, headers=cors_headers())

async def api_parser_sources_update(request: web.Request) -> web.Response:
    """PUT /api/parser/sources/{chat_id}  {chat_title, chat_username, source_type}"""
    from database import update_parser_source
    import aiosqlite
    from database import DB
    chat_id = int(request.match_info['chat_id'])
    data = await request.json()
    ok = await update_parser_source(
        chat_id,
        data.get('chat_title', ''),
        data.get('chat_username', ''),
    )
    # Also update source_type if provided
    if 'source_type' in data:
        try:
            async with aiosqlite.connect(DB) as db:
                await db.execute(
                    "UPDATE parser_sources SET source_type=? WHERE chat_id=?",
                    (data['source_type'], chat_id)
                )
                await db.commit()
        except Exception:
            pass
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_links_get(request: web.Request) -> web.Response:
    """GET /api/parser/links"""
    from database import get_parser_message_links
    links = await get_parser_message_links()
    return web.json_response(links, headers=cors_headers())


async def api_parser_links_add(request: web.Request) -> web.Response:
    """POST /api/parser/links  {url, label}"""
    import re
    from database import add_parser_message_link
    try:
        data = await request.json()
    except Exception:
        return web.json_response({'ok': False, 'error': 'bad json'}, status=400, headers=cors_headers())
    url = data.get('url', '').strip()
    label = data.get('label', '').strip()

    chat_id, msg_id = None, None
    m = re.search(r't\.me/c/(\d+)/(\d+)', url)
    if m:
        chat_id = -int("100" + m.group(1))
        msg_id = int(m.group(2))
    else:
        m2 = re.search(r't\.me/([A-Za-z][A-Za-z0-9_]{2,})/(\d+)', url)
        if m2:
            username = m2.group(1)
            msg_id = int(m2.group(2))
            userbot = request.app.get('userbot')
            if userbot:
                try:
                    chat = await userbot.get_chat(username)
                    chat_id = chat.id
                except Exception:
                    pass
    if not chat_id or not msg_id:
        return web.json_response({'ok': False, 'error': 'Неверный формат ссылки. Поддерживается: https://t.me/c/CHATID/MSGID или https://t.me/username/MSGID'}, headers=cors_headers())
    ok = await add_parser_message_link(chat_id, msg_id, label)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_links_delete(request: web.Request) -> web.Response:
    """DELETE /api/parser/links/{id}"""
    from database import delete_parser_message_link
    link_id = int(request.match_info['id'])
    await delete_parser_message_link(link_id)
    return web.json_response({'ok': True}, headers=cors_headers())


async def api_parser_links_toggle(request: web.Request) -> web.Response:
    """PATCH /api/parser/links/{id}/toggle"""
    from database import toggle_parser_link_active
    link_id = int(request.match_info['id'])
    data = await request.json()
    is_active = bool(data.get('is_active', True))
    ok = await toggle_parser_link_active(link_id, is_active)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_rounding_get(request: web.Request) -> web.Response:
    from database import get_parser_rounding_rules
    rules = await get_parser_rounding_rules()
    return web.json_response(rules, headers=cors_headers())


async def api_rounding_add(request: web.Request) -> web.Response:
    from database import add_parser_rounding_rule
    data = await request.json()
    ok = await add_parser_rounding_rule(
        int(data.get('price_min', 0)),
        int(data.get('price_max', 9999999)),
        int(data.get('margin', 0)),
        int(data.get('round_to', 1000)),
    )
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_rounding_delete(request: web.Request) -> web.Response:
    from database import delete_parser_rounding_rule
    rule_id = int(request.match_info['id'])
    ok = await delete_parser_rounding_rule(rule_id)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_parser_reparse(request: web.Request) -> web.Response:
    """POST /api/parser/reparse  {chat_ids: [...]}  — re-parse recent messages and save to DB"""
    import json as _json
    from parser_module import process_parser_message
    from database import get_parser_source, get_parser_sources

    userbot = request.app.get('userbot')
    if not userbot:
        return web.json_response({'ok': False, 'error': 'Userbot не подключён'}, status=503, headers=cors_headers())

    try:
        data = await request.json()
    except Exception:
        data = {}

    chat_ids = data.get('chat_ids', [])
    if not chat_ids:
        sources = await get_parser_sources()
        chat_ids = [s['chat_id'] for s in sources if s.get('is_active')]

    total = 0
    errors = []
    for chat_id in chat_ids[:10]:
        try:
            src = await get_parser_source(chat_id)
            if not src: continue
            chat_title = src.get('chat_title', str(chat_id))
            fb = _json.loads(src.get('filter_brands') or '[]')
            fc = _json.loads(src.get('filter_categories') or '[]')
            
            # Если источник "обновляемый", парсим только его привязанные ссылки
            if src.get('source_type') == 'updated':
                from database import get_links_by_source
                links = await get_links_by_source(chat_id)
                for lnk in links:
                    try:
                        ms = await userbot.get_messages(lnk['chat_id'], lnk['message_id'])
                        m = ms if not isinstance(ms, list) else (ms[0] if ms else None)
                        if not m: continue
                        txt = m.text or m.caption or ''
                        if not txt or len(txt) < 5: continue
                        count = await process_parser_message(txt, chat_title, lnk['chat_id'],
                                                              filter_brands=fb, filter_categories=fc)
                        total += count
                    except Exception: continue
                continue

            # Для "новых" - парсим последние 30 сообщений (один прайс = одно сообщение, но их несколько)
            async for msg in userbot.get_chat_history(chat_id, limit=30):
                text = msg.text or msg.caption or ''
                if not text or len(text) < 5:
                    continue
                count = await process_parser_message(text, chat_title, chat_id,
                                                      filter_brands=fb, filter_categories=fc)
                total += count
        except Exception as e:
            errors.append(str(e))
    return web.json_response({'ok': True, 'total': total, 'errors': errors}, headers=cors_headers())


async def api_parser_reparse_links(request: web.Request) -> web.Response:
    """POST /api/parser/sources/{chat_id}/links/reparse  — force re-parse all tracked messages"""
    import hashlib, json as _json
    from parser_module import process_parser_message
    from database import get_links_by_source, update_parser_message_link_hash, get_parser_source

    userbot = request.app.get('userbot')
    if not userbot:
        return web.json_response({'ok': False, 'error': 'Userbot не подключён'}, status=503, headers=cors_headers())

    source_chat_id = int(request.match_info['chat_id'])
    src = await get_parser_source(source_chat_id)
    fb = _json.loads(src.get('filter_brands') or '[]') if src else []
    fc = _json.loads(src.get('filter_categories') or '[]') if src else []

    links = await get_links_by_source(source_chat_id)
    if not links:
        return web.json_response({'ok': True, 'total': 0, 'message': 'Нет ссылок'}, headers=cors_headers())

    total = 0
    for link in links:
        try:
            messages = await userbot.get_messages(link['chat_id'], link['message_id'])
            msg = messages if not isinstance(messages, list) else (messages[0] if messages else None)
            if not msg:
                continue
            text = msg.text or msg.caption or ''
            if not text or len(text) < 5:
                continue
            chat_title = link.get('label') or str(link['chat_id'])
            
            # СОХРАНЯЕМ СЫРОЙ ТЕКСТ ДЛЯ АНАЛИЗА (debug_raw_msg.txt)
            try:
                with open("/root/sellbuybot/debug_raw_msg.txt", "w", encoding="utf-8") as f:
                    f.write(f"--- SOURCE: {chat_title} ({link['chat_id']}) ---\n")
                    f.write(text)
            except Exception as e:
                logger.error(f"Could not save debug dump: {e}")

            count = await process_parser_message(text, chat_title, link['chat_id'],
                                                  filter_brands=fb, filter_categories=fc)
            content_hash = hashlib.md5(text.encode()).hexdigest()
            await update_parser_message_link_hash(link['id'], content_hash)
            total += count
        except Exception:
            pass
    return web.json_response({'ok': True, 'total': total}, headers=cors_headers())


async def api_parser_test(request: web.Request) -> web.Response:
    """POST /api/parser/test  {chat_ids: [...]}"""
    from parser_engine import parse_pricelist, parse_message
    from database import get_parser_sources
    from datetime import datetime, timezone

    userbot = request.app.get('userbot')
    if not userbot:
        return web.json_response({'ok': False, 'error': 'Userbot не подключён'}, status=503, headers=cors_headers())

    try:
        data = await request.json()
    except Exception:
        data = {}

    requested_ids = data.get('chat_ids', [])

    # If no specific IDs — use all active sources
    if not requested_ids:
        sources = await get_parser_sources()
        requested_ids = [s['chat_id'] for s in sources if s.get('is_active')]

    if not requested_ids:
        return web.json_response({'ok': True, 'results': []}, headers=cors_headers())

    today_start = datetime.now(tz=timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    results = []

    for chat_id in requested_ids[:5]:  # limit to 5 chats per call
        chat_result = {'chat_id': chat_id, 'chat_title': str(chat_id), 'messages_scanned': 0, 'items_found': []}
        try:
            async for msg in userbot.get_chat_history(chat_id, limit=300):
                msg_date = msg.date
                if msg_date is not None:
                    if msg_date.tzinfo is None:
                        msg_date = msg_date.replace(tzinfo=timezone.utc)
                    if msg_date < today_start:
                        break
                text = msg.text or msg.caption or ''
                if not text or len(text) < 5:
                    continue
                chat_result['messages_scanned'] += 1
                chat_result['chat_title'] = getattr(msg.chat, 'title', None) or str(chat_id)

                items = parse_pricelist(text)
                if not items:
                    parsed = parse_message(text)
                    if parsed.get('brand') and (parsed.get('price') or 0) > 0:
                        items = [parsed]

                from parser_module import _SKIP_CATEGORIES, _ALLOWED_CATEGORIES, _SKIP_MSG_TYPES
                for item in items:
                    cat = item.get('category', '') or ''
                    msg_t = item.get('msg_type', '') or ''
                    if not item.get('brand') or (item.get('price') or 0) <= 0:
                        continue
                    if cat in _SKIP_CATEGORIES or msg_t in _SKIP_MSG_TYPES:
                        continue
                    if cat and cat not in _ALLOWED_CATEGORIES:
                        continue
                    chat_result['items_found'].append({
                        'text_preview': text[:120],
                        'brand': item.get('brand', ''),
                        'product': item.get('product', ''),
                        'model': item.get('model', ''),
                        'storage': item.get('storage', ''),
                        'price': item.get('price', 0),
                        'category': cat,
                    })
        except Exception as e:
            chat_result['error'] = str(e)
            logger.error(f"[PARSER TEST] chat {chat_id}: {e}")

        results.append(chat_result)

    return web.json_response({'ok': True, 'results': results}, headers=cors_headers())


async def api_requests_catalog(request: web.Request) -> web.Response:
    """GET /api/requests/catalog — brand→products→models tree from dictionaries.py"""
    from dictionaries import BRANDS
    catalog = {}
    for brand, bdata in BRANDS.items():
        products = {}
        for product, pdata in bdata.get('products', {}).items():
            models = list(pdata.get('models', {}).keys())
            products[product] = {'category': pdata.get('category', ''), 'models': models}
        catalog[brand] = products
    return web.json_response(catalog, headers=cors_headers())


async def api_requests_history(request: web.Request) -> web.Response:
    """GET /api/requests/history/{user_id}"""
    from database import get_request_history
    user_id = int(request.match_info['user_id'])
    history = await get_request_history(user_id)
    return web.json_response(history, headers=cors_headers())


async def api_requests_saved_get(request: web.Request) -> web.Response:
    """GET /api/requests/saved/{user_id}"""
    from database import get_saved_requests
    user_id = int(request.match_info['user_id'])
    reqs = await get_saved_requests(user_id)
    return web.json_response(reqs, headers=cors_headers())


async def api_requests_save(request: web.Request) -> web.Response:
    """POST /api/requests/save"""
    from database import save_request
    data = await request.json()
    req_id = await save_request(
        int(data['user_id']),
        data.get('name', ''),
        data.get('items', []),
        data.get('text', ''),
        data.get('chats', []),
    )
    return web.json_response({'ok': True, 'id': req_id}, headers=cors_headers())


async def api_requests_update(request: web.Request) -> web.Response:
    """PUT /api/requests/saved/{id}"""
    from database import update_request
    req_id = int(request.match_info['id'])
    data = await request.json()
    ok = await update_request(
        req_id,
        int(data['user_id']),
        data.get('name', ''),
        data.get('items', []),
        data.get('text', ''),
        data.get('chats', []),
    )
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_requests_delete(request: web.Request) -> web.Response:
    """DELETE /api/requests/saved/{id}"""
    from database import delete_request
    req_id = int(request.match_info['id'])
    user_id = int(request.rel_url.query.get('user_id', 0))
    ok = await delete_request(req_id, user_id)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def api_requests_send(request: web.Request) -> web.Response:
    """POST /api/requests/send — отправляет текст в выбранные чаты через Telethon"""
    import sessions as user_sessions
    from database import add_request_history, create_request_session
    from request_monitor import start_session_monitor
    data = await request.json()
    user_id = int(data['user_id'])
    text = data.get('text', '').strip()
    chats = data.get('chats', [])
    items = data.get('items', [])
    name = data.get('name', '') or (items[0].get('brand', '') + ' ' + items[0].get('product', '') if items else text[:40])

    if not text:
        return web.json_response({'ok': False, 'error': 'Пустой текст'}, headers=cors_headers())
    if not chats:
        return web.json_response({'ok': False, 'error': 'Не выбраны чаты'}, headers=cors_headers())

    client = await user_sessions.get_client(user_id)
    if not client and user_id == await _main_userbot_id():
        # Владелец главной сессии (авторизован один раз при настройке) —
        # шлём от его имени через уже подключённый главный юзербот
        client = _MainUserbotSender(_get_main_userbot())
        logger.info(f"[REQUESTS] send: {user_id} = главный юзербот, шлём от его имени")
    if not client:
        # Другой админ без своей сессии → фолбэк на живую юзербот-сессию
        fb = await _fallback_sender_uid(user_id)
        if fb:
            client = await user_sessions.get_client(fb)
            logger.info(f"[REQUESTS] send: у {user_id} нет сессии, фолбэк на юзербот {fb}")
    if not client:
        return web.json_response(
            {'ok': False, 'error': 'Нет авторизации Telethon. Войдите через /auth в боте.'},
            headers=cors_headers()
        )

    sent = []
    failed = []
    not_member = []  # чёткое разделение: не состоит в чате
    try:
        for chat in chats:
            try:
                await client.send_message(chat, text)
                sent.append(chat)
            except Exception as e:
                err_str = str(e)
                if 'not a participant' in err_str.lower() or 'USER_NOT_PARTICIPANT' in err_str:
                    not_member.append(chat)
                    failed.append({'chat': chat, 'error': f'Вы не состоите в чате @{chat}'})
                else:
                    failed.append({'chat': chat, 'error': err_str})
    finally:
        await client.disconnect()

    # Сохраняем в историю
    for item in items:
        if item.get('brand') or item.get('product'):
            await add_request_history(
                user_id,
                item.get('brand', ''),
                item.get('product', ''),
                item.get('model', ''),
                item.get('storage', ''),
            )

    session_id = None
    if sent:
        # Создаём сессию мониторинга на 10 минут
        session_id = await create_request_session(
            user_id=user_id,
            name=name.strip(),
            text=text,
            items=items,
            chats=sent,
            duration_minutes=10,
        )
        # Запускаем мониторинг входящих DM
        if _bot:
            start_session_monitor(_bot, user_id, session_id)

    return web.json_response({
        'ok': len(sent) > 0,
        'sent': sent,
        'failed': failed,
        'not_member': not_member,
        'session_id': session_id,
        'monitoring': session_id is not None,
    }, headers=cors_headers())


# api/requests/chats/* — устаревшие эндпоинты, заменены на api/my_chats/*
# Оставлены только роуты (ниже), они теперь проксируют на новые обработчики
async def api_user_chats_get(request: web.Request) -> web.Response:
    """GET /api/requests/chats/{user_id} — проксирует на api_my_chats"""
    return await api_my_chats(request)

async def api_user_chats_add(request: web.Request) -> web.Response:
    """POST /api/requests/chats — проксирует на api_my_chats_add"""
    return await api_my_chats_add(request)

async def api_user_chats_update(request: web.Request) -> web.Response:
    """PUT /api/requests/chats/{id} — проксирует на api_my_chats_update"""
    return await api_my_chats_update(request)

async def api_user_chats_delete(request: web.Request) -> web.Response:
    """DELETE /api/requests/chats/{id} — проксирует на api_my_chats_delete"""
    return await api_my_chats_delete(request)



async def api_requests_rename(request: web.Request) -> web.Response:
    """PATCH /api/requests/saved/{id}/rename"""
    from database import rename_saved_request
    req_id = int(request.match_info['id'])
    data = await request.json()
    user_id = int(data.get('user_id', 0))
    name = data.get('name', '').strip()
    if not name:
        return web.json_response({'ok': False, 'error': 'name required'}, status=400, headers=cors_headers())
    ok = await rename_saved_request(req_id, user_id, name)
    return web.json_response({'ok': ok}, headers=cors_headers())


async def handle_options(request: web.Request) -> web.Response:
    """OPTIONS preflight для CORS"""
    return web.Response(headers=cors_headers())


async def api_my_chats(request: web.Request):
    uid = int(request.match_info['user_id'])
    from config import ADMIN_IDS
    import aiosqlite
    import json
    from database import DB
    
    chats = []
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row
        
        # 1. Get user's monitor chats
        monitor_chats = []
        cursor = await db.execute("SELECT monitor_chats FROM radar_settings WHERE user_id=?", (uid,))
        row = await cursor.fetchone()
        if row and row['monitor_chats']:
            try:
                monitor_chats = json.loads(row['monitor_chats'])
            except:
                pass
                
        # 2. Get chats added by this user or global chats
        if uid in ADMIN_IDS:
            cursor = await db.execute("SELECT * FROM parser_sources WHERE added_by > 0 ORDER BY added_at DESC")
        else:
            try:
                cursor = await db.execute("SELECT * FROM parser_sources WHERE added_by=? OR is_global=1 ORDER BY added_at DESC", (uid,))
            except Exception:
                cursor = await db.execute("SELECT * FROM parser_sources WHERE added_by=? ORDER BY added_at DESC", (uid,))
                
        rows = [dict(r) for r in await cursor.fetchall()]
        
        # 3. If any monitor_chats are missing from rows, they might have been added by another account. Fetch them!
        if uid not in ADMIN_IDS and monitor_chats:
            existing_unames = {str(r.get('chat_username') or '').replace('@', '').lower() for r in rows}
            existing_ids = {str(r.get('chat_id') or '') for r in rows}
            
            missing_chats = [c for c in monitor_chats if str(c).replace('@', '').lower() not in existing_unames and str(c) not in existing_ids]
            if missing_chats:
                placeholders = ','.join(['?'] * len(missing_chats))
                numeric_missing = [c for c in missing_chats if str(c).lstrip('-').isdigit()]
                
                query = f"SELECT * FROM parser_sources WHERE chat_username IN ({placeholders})"
                params = list(missing_chats)
                
                if numeric_missing:
                    placeholders_num = ','.join(['?'] * len(numeric_missing))
                    query += f" OR chat_id IN ({placeholders_num})"
                    params.extend(numeric_missing)
                    
                cursor = await db.execute(query, params)
                extra_rows = [dict(r) for r in await cursor.fetchall()]
                
                for er in extra_rows:
                    if er['id'] not in [r['id'] for r in rows]:
                        rows.append(er)
                        
        chats = rows
        
    return web.json_response(chats, headers=cors_headers())


async def api_my_chats_add(request: web.Request):
    data = await request.json()
    uid = data.get("uid")
    title = data.get("title", "")
    link = data.get("link", "")
    chat_id_raw = data.get("chat_id", "")
    is_global = 1 if data.get("is_global") else 0

    chat_id = None
    if chat_id_raw:
        try:
            chat_id = int(chat_id_raw)
        except ValueError:
            pass

    username = link.split("/")[-1] if "/" in link else link.replace("@", "")
    import aiosqlite
    from database import DB

    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row

        if chat_id:
            cursor = await db.execute("SELECT * FROM parser_sources WHERE chat_id=?", (chat_id,))
        else:
            cursor = await db.execute("SELECT * FROM parser_sources WHERE chat_username=? AND chat_username!=''", (username,))

        existing = await cursor.fetchone()

        if existing:
            # Update is_global if changed
            await db.execute(
                "UPDATE parser_sources SET is_global=? WHERE id=?",
                (is_global, existing['id'])
            )
            await db.commit()
            chat_obj = dict(existing)
            chat_obj['is_global'] = is_global
            
            # Sync with monitor_chats
            monitor_val = username if username else str(chat_id)
            if monitor_val:
                import json
                c_rad = await db.execute("SELECT monitor_chats FROM radar_settings WHERE user_id=?", (uid,))
                r_row = await c_rad.fetchone()
                current_monitor = []
                if r_row and r_row['monitor_chats']:
                    try:
                        current_monitor = json.loads(r_row['monitor_chats'])
                    except:
                        pass
                if monitor_val not in current_monitor:
                    current_monitor.append(monitor_val)
                    await db.execute(
                        "INSERT INTO radar_settings (user_id, monitor_chats) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET monitor_chats=?",
                        (uid, json.dumps(current_monitor), json.dumps(current_monitor))
                    )
                    await db.commit()
            
            return web.json_response({"success": True, "chat": chat_obj}, headers=cors_headers())

        try:
            await db.execute(
                "INSERT INTO parser_sources (chat_id, chat_title, chat_username, source_type, added_by, is_global) VALUES (?, ?, ?, ?, ?, ?)",
                (chat_id, title, username, 'radar', uid, is_global)
            )
            await db.commit()
            
            # Sync with monitor_chats
            monitor_val = username if username else str(chat_id)
            if monitor_val:
                import json
                c_rad = await db.execute("SELECT monitor_chats FROM radar_settings WHERE user_id=?", (uid,))
                r_row = await c_rad.fetchone()
                current_monitor = []
                if r_row and r_row['monitor_chats']:
                    try:
                        current_monitor = json.loads(r_row['monitor_chats'])
                    except:
                        pass
                if monitor_val not in current_monitor:
                    current_monitor.append(monitor_val)
                    await db.execute(
                        "INSERT INTO radar_settings (user_id, monitor_chats) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET monitor_chats=?",
                        (uid, json.dumps(current_monitor), json.dumps(current_monitor))
                    )
                    await db.commit()
                    
            cursor = await db.execute("SELECT * FROM parser_sources WHERE id=last_insert_rowid()")
            new_chat = await cursor.fetchone()
            return web.json_response({"success": True, "chat": dict(new_chat)}, headers=cors_headers())
        except Exception as e:
            import logging
            logging.error(f"Failed to add parser source: {e}")
            return web.json_response({"success": False, "error": str(e)}, headers=cors_headers())

async def api_my_chats_delete(request: web.Request):
    data = await request.json()
    source_id = data.get("id")
    if source_id:
        from database import delete_parser_source
        await delete_parser_source(int(source_id))
        return web.json_response({"success": True})
    return web.json_response({"success": False})

async def api_my_chats_update(request: web.Request):
    data = await request.json()
    chat_id_db = data.get("id")
    chat_id_raw = data.get("chat_id", "")
    title = data.get("title", "").strip()
    link = data.get("link", "").strip()

    if not chat_id_db:
        return web.json_response({"success": False, "error": "No DB ID"}, headers=cors_headers())

    import aiosqlite
    from database import DB
    try:
        async with aiosqlite.connect(DB) as db:
            db.row_factory = aiosqlite.Row
            # Fetch current values so we don't overwrite with empty
            cur = await db.execute("SELECT chat_id, chat_title, chat_username FROM parser_sources WHERE id=?", (int(chat_id_db),))
            existing = await cur.fetchone()
            if not existing:
                return web.json_response({"success": False, "error": "Not found"}, headers=cors_headers())

            new_chat_id = existing['chat_id']
            if chat_id_raw:
                try:
                    new_chat_id = int(chat_id_raw)
                except ValueError:
                    pass

            new_username = existing['chat_username']
            if link:
                new_username = link.split("/")[-1] if "/" in link else link.replace("@", "")

            new_title = title if title else existing['chat_title']

            await db.execute(
                "UPDATE parser_sources SET chat_id=?, chat_title=?, chat_username=? WHERE id=?",
                (new_chat_id, new_title, new_username, int(chat_id_db))
            )
            await db.commit()
        return web.json_response({"success": True}, headers=cors_headers())
    except Exception as e:
        import logging
        logging.error(f"Failed to update parser source: {e}")
        return web.json_response({"success": False, "error": str(e)}, headers=cors_headers())

async def run_webapp_server(bot_instance=None, userbot_instance=None):
    """Запускает aiohttp-сервер"""
    global _bot
    _bot = bot_instance
    app = web.Application(middlewares=[auth_middleware])
    app['userbot'] = userbot_instance
    app.router.add_route("OPTIONS", "/{path_info:.*}", handle_options)
    app.router.add_get("/", serve_index)
    app.router.add_post("/api/web-login/start", api_web_login_start)
    app.router.add_post("/api/web-login/claim", api_web_login_claim)
    app.router.add_get("/static/{filename}", serve_static)
    app.router.add_get("/{filename}", serve_html)
    app.router.add_get("/webapp/{filename}", serve_html)
    app.router.add_get("/api/dashboard", api_dashboard)
    app.router.add_get("/api/parser/monitor", api_parser_monitor)
    app.router.add_get("/api/catalog", api_catalog)
    app.router.add_get("/api/dict", api_dict)
    app.router.add_get("/api/parser/suspicious", api_parser_suspicious)
    app.router.add_delete("/api/parser/suspicious/{id}", api_parser_suspicious_delete)
    app.router.add_post("/api/parser/refresh", api_parser_refresh)
    app.router.add_post("/api/parser/refresh/{chat_id}", api_parser_refresh_one)
    app.router.add_get("/api/categories", api_categories)
    app.router.add_get("/api/client-categories", api_client_categories_get)
    app.router.add_post("/api/client-categories", api_client_categories_post)
    app.router.add_post("/api/price-override", api_price_override)
    app.router.add_get("/api/price-window", api_price_window)
    app.router.add_get("/api/me", api_me)
    app.router.add_get("/api/price-request-routing", api_price_request_routing)
    app.router.add_post("/api/price-request-routing", api_price_request_routing)
    app.router.add_get("/api/notification-sources", api_notification_sources)
    app.router.add_post("/api/notification-sources", api_notification_sources)
    app.router.add_get("/api/master-prices", api_master_prices)
    app.router.add_get("/api/product-photos", api_product_photos)
    app.router.add_post("/api/product-photo", api_product_photo_upload)
    app.router.add_delete("/api/product-photo", api_product_photo_delete)
    app.router.add_get("/photos/{filename}", serve_photo)
    app.router.add_get("/api/radar/{user_id}", api_radar_settings)
    app.router.add_post("/api/radar/save", api_radar_save)
    app.router.add_get("/api/radar/presets/{user_id}", api_presets_list)
    app.router.add_post("/api/radar/presets", api_presets_save)
    app.router.add_delete("/api/radar/presets/{id}", api_presets_delete)
    app.router.add_get("/api/autopost/{user_id}", api_autopost_settings)
    app.router.add_get("/api/autopost/{user_id}/preview", api_autopost_preview)
    app.router.add_get("/api/autoreply/{user_id}", api_autoreply_settings)
    app.router.add_get("/api/pricelist/{user_id}", api_pricelist)
    app.router.add_get("/api/templates/{user_id}", api_templates_list)
    app.router.add_post("/api/templates/add", api_templates_add)
    app.router.add_post("/api/templates/update", api_templates_update)
    app.router.add_delete("/api/templates/{id}", api_templates_delete)
    app.router.add_get("/api/chats", api_monitored_chats)
    app.router.add_get("/api/my_chats/{user_id}", api_my_chats)
    app.router.add_post("/api/my_chats/add", api_my_chats_add)
    app.router.add_post("/api/my_chats/update", api_my_chats_update)
    app.router.add_post("/api/my_chats/delete", api_my_chats_delete)
    app.router.add_get("/api/predefined_chats", api_predefined_chats)
    app.router.add_get("/api/analytics", api_analytics)
    app.router.add_get("/api/analytics/bot-usage", api_bot_usage)
    app.router.add_get("/api/analytics/bot-customers", api_bot_customers)
    app.router.add_get("/api/analytics/novelties", api_novelty_candidates)
    app.router.add_get("/api/analytics/demand", api_analytics_demand)
    app.router.add_get("/api/analytics/supply", api_analytics_supply)
    app.router.add_get("/api/analytics/margin", api_analytics_margin)
    app.router.add_get("/api/analytics/service", api_analytics_service)
    app.router.add_get("/api/analytics/search", api_analytics_search)
    app.router.add_get("/api/analytics/popular", api_analytics_popular)
    app.router.add_get("/api/analytics/demand/detail", api_demand_position_detail)
    app.router.add_get("/api/analytics/demand/paged", api_demand_paged)
    app.router.add_get("/api/analytics/demand/brands", api_demand_top_brands)
    app.router.add_get("/api/analytics/supply/sellers", api_supply_sellers)
    app.router.add_get("/api/analytics/service/categories", api_service_categories)
    app.router.add_get("/api/analytics/overview/v2", api_overview_v2)
    app.router.add_get("/api/analytics/search/autocomplete", api_search_autocomplete)
    app.router.add_get("/api/rules/{user_id}", api_rules_list)
    app.router.add_post("/api/rules/save", api_rules_save)
    app.router.add_delete("/api/rules/{id}", api_rules_delete)
    app.router.add_post("/api/rules/toggle", api_rules_toggle)
    app.router.add_get("/api/auth/status/{user_id}", api_auth_status)
    app.router.add_post("/api/auth/start", api_auth_start)
    app.router.add_post("/api/auth/code", api_auth_code)
    app.router.add_post("/api/auth/2fa", api_auth_2fa)
    app.router.add_post("/api/auth/logout", api_auth_logout)
    app.router.add_post("/api/auth/qr/start", api_auth_qr_start)
    app.router.add_get("/api/auth/qr/status/{user_id}", api_auth_qr_status)
    app.router.add_get("/api/auth/qr/image/{user_id}", api_auth_qr_image)
    app.router.add_post("/api/auth/qr/2fa", api_auth_qr_2fa)
    app.router.add_get("/api/parser/sources", api_parser_sources_get)
    app.router.add_post("/api/parser/sources", api_parser_sources_add)
    app.router.add_delete("/api/parser/sources/{chat_id}", api_parser_sources_delete)
    app.router.add_post("/api/parser/sources/{chat_id}/toggle", api_parser_sources_toggle)
    app.router.add_post("/api/parser/sources/bulk_toggle", api_parser_sources_bulk_toggle)
    app.router.add_get("/api/parser/markup", api_parser_markup_get)
    app.router.add_post("/api/parser/markup", api_parser_markup_add)
    app.router.add_delete("/api/parser/markup", api_parser_markup_clear)
    app.router.add_delete("/api/parser/markup/{rule_id}", api_parser_markup_delete)
    app.router.add_get("/api/parser/items", api_parser_items_get)
    app.router.add_delete("/api/parser/items", api_parser_items_clear)
    app.router.add_get("/api/parser/export/{type}", api_parser_export_get)
    app.router.add_post("/api/parser/export/{type}", api_parser_export_save)
    app.router.add_post("/api/parser/export/{type}/run", api_parser_export_run)
    app.router.add_delete("/api/parser/export/{type}/sheet", api_parser_export_clear_sheet)
    app.router.add_get("/api/parser/stats", api_parser_stats)
    # ── аналитика v2 ──
    app.router.add_get("/api/analytics/v2/overview",       api_overview_v2_new)
    app.router.add_get("/api/analytics/velocity",           api_analytics_velocity)
    app.router.add_get("/api/analytics/chats",              api_analytics_chats)
    app.router.add_get("/api/analytics/price-history",      api_analytics_price_history)
    app.router.add_get("/api/analytics/timeline-extended",  api_analytics_timeline_ext)
    app.router.add_get("/api/analytics/price-stats-v2",     api_analytics_price_stats_v2)
    app.router.add_put("/api/parser/sources/{chat_id}", api_parser_sources_update)
    app.router.add_get("/api/parser/sources/{chat_id}/filter", api_source_filter_get)
    app.router.add_post("/api/parser/sources/{chat_id}/filter", api_source_filter_save)
    app.router.add_get("/api/parser/sources/{chat_id}/links", api_source_links_get)
    app.router.add_post("/api/parser/sources/{chat_id}/links", api_source_links_add)
    app.router.add_get("/api/parser/links", api_parser_links_get)
    app.router.add_post("/api/parser/links", api_parser_links_add)
    app.router.add_delete("/api/parser/links/{id}", api_parser_links_delete)
    app.router.add_patch("/api/parser/links/{id}/toggle", api_parser_links_toggle)
    app.router.add_get("/api/parser/rounding", api_rounding_get)
    app.router.add_post("/api/parser/rounding", api_rounding_add)
    app.router.add_delete("/api/parser/rounding/{id}", api_rounding_delete)
    app.router.add_post("/api/parser/reparse", api_parser_reparse)
    app.router.add_post("/api/parser/sources/{chat_id}/links/reparse", api_parser_reparse_links)
    app.router.add_post("/api/parser/test", api_parser_test)
    app.router.add_get("/api/requests/catalog", api_requests_catalog)
    app.router.add_get("/api/requests/history/{user_id}", api_requests_history)
    app.router.add_get("/api/requests/saved/{user_id}", api_requests_saved_get)
    app.router.add_post("/api/requests/save", api_requests_save)
    app.router.add_put("/api/requests/saved/{id}", api_requests_update)
    app.router.add_patch("/api/requests/saved/{id}/rename", api_requests_rename)
    app.router.add_delete("/api/requests/saved/{id}", api_requests_delete)
    app.router.add_post("/api/requests/send", api_requests_send)
    app.router.add_get("/api/requests/chats/{user_id}", api_user_chats_get)
    app.router.add_post("/api/requests/chats", api_user_chats_add)
    app.router.add_put("/api/requests/chats/{id}", api_user_chats_update)
    app.router.add_delete("/api/requests/chats/{id}", api_user_chats_delete)
    app.router.add_post("/api/admin/aggregate", api_admin_aggregate)  # #4
    app.router.add_get("/api/analytics/supply-prices", api_supply_prices)  # #12

    runner = web.AppRunner(app)
    await runner.setup()

    # HTTP на 127.0.0.1:9443 — SSL терминирует nginx (proxy_pass → бот)
    # Порт 443 освобождён для nginx/WordPress (dieza.net)
    bot_port = int(os.environ.get("BOT_WEBAPP_PORT", "9443"))
    site = web.TCPSite(runner, "127.0.0.1", bot_port)
    await site.start()
    logger.info(f"🌐 Web App server listening on http://127.0.0.1:{bot_port} (nginx proxies HTTPS)")

    # Держим сервер живым
    while True:
        await __import__("asyncio").sleep(3600)
