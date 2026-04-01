"""
Web App сервер на aiohttp.
Раздаёт HTML-страницы и API-эндпоинты для Telegram Mini Apps.
"""
import hmac
import hashlib
import json
import logging
import urllib.parse
from pathlib import Path

import ssl

from aiohttp import web

from config import BOT_TOKEN, WEBAPP_PORT, SSL_CERT, SSL_KEY, PREDEFINED_CHATS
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
)

_bot = None

logger = logging.getLogger(__name__)
WEBAPP_DIR = Path(__file__).parent / "webapp"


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
        "Access-Control-Allow-Methods": "GET, POST, DELETE, PATCH, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Init-Data",
    }


async def serve_html(request: web.Request) -> web.Response:
    """Отдаёт HTML-страницы из папки webapp/"""
    filename = request.match_info.get("filename", "index.html")
    path = WEBAPP_DIR / filename
    if not path.exists() or not path.suffix == ".html":
        raise web.HTTPNotFound()
    content = path.read_text(encoding="utf-8")
    headers = {**cors_headers(), "Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
    return web.Response(text=content, content_type="text/html", charset="utf-8", headers=headers)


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

async def api_auth_status(request: web.Request) -> web.Response:
    """GET /api/auth/status/{user_id}"""
    import sessions as user_sessions
    uid = int(request.match_info["user_id"])
    authorised = await user_sessions.is_authorised(uid)
    return web.json_response({"authorised": authorised}, headers=cors_headers())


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
    from parser_module import clear_sheet
    from config import GSHEETS_CREDS_FILE
    etype = request.match_info['type']
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    sheet_id = body.get('sheet_id', '')
    if not sheet_id:
        return web.json_response({'ok': False, 'message': 'Sheet ID не указан'}, headers=cors_headers())
    success, msg = await clear_sheet(sheet_id, GSHEETS_CREDS_FILE)
    return web.json_response({'ok': success, 'message': msg}, headers=cors_headers())


async def api_parser_stats(request: web.Request) -> web.Response:
    """GET /api/parser/stats"""
    try:
        from database import get_parser_stats
        stats = await get_parser_stats()
        return web.json_response(stats, headers=cors_headers())
    except Exception as e:
        logger.error(f"Parser stats error: {e}")
        return web.json_response({
            'total_items': 0,
            'sources_count': 0,
            'last_update': None,
        }, headers=cors_headers())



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

            # Для "новых" - парсим только ПОСЛЕДНЕЕ сообщение
            async for msg in userbot.get_chat_history(chat_id, limit=1):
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
    from database import add_request_history
    data = await request.json()
    user_id = int(data['user_id'])
    text = data.get('text', '').strip()
    chats = data.get('chats', [])
    items = data.get('items', [])

    if not text:
        return web.json_response({'ok': False, 'error': 'Пустой текст'}, headers=cors_headers())
    if not chats:
        return web.json_response({'ok': False, 'error': 'Не выбраны чаты'}, headers=cors_headers())

    client = await user_sessions.get_client(user_id)
    if not client:
        return web.json_response({'ok': False, 'error': 'Нет авторизации. Войдите через /auth'}, headers=cors_headers())

    sent = []
    failed = []
    try:
        for chat in chats:
            try:
                await client.send_message(chat, text)
                sent.append(chat)
            except Exception as e:
                failed.append({'chat': chat, 'error': str(e)})
    finally:
        await client.disconnect()

    # Record history entries
    for item in items:
        if item.get('brand') or item.get('product'):
            await add_request_history(
                user_id,
                item.get('brand', ''),
                item.get('product', ''),
                item.get('model', ''),
                item.get('storage', ''),
            )

    return web.json_response({
        'ok': len(sent) > 0,
        'sent': sent,
        'failed': failed,
    }, headers=cors_headers())


async def handle_options(request: web.Request) -> web.Response:
    """OPTIONS preflight для CORS"""
    return web.Response(headers=cors_headers())


async def run_webapp_server(bot_instance=None, userbot_instance=None):
    """Запускает aiohttp-сервер"""
    global _bot
    _bot = bot_instance
    app = web.Application()
    app['userbot'] = userbot_instance
    app.router.add_route("OPTIONS", "/{path_info:.*}", handle_options)
    app.router.add_get("/{filename}", serve_html)
    app.router.add_get("/webapp/{filename}", serve_html)
    app.router.add_get("/api/categories", api_categories)
    app.router.add_get("/api/radar/{user_id}", api_radar_settings)
    app.router.add_post("/api/radar/save", api_radar_save)
    app.router.add_get("/api/radar/presets/{user_id}", api_presets_list)
    app.router.add_post("/api/radar/presets", api_presets_save)
    app.router.add_delete("/api/radar/presets/{id}", api_presets_delete)
    app.router.add_get("/api/autopost/{user_id}", api_autopost_settings)
    app.router.add_get("/api/autoreply/{user_id}", api_autoreply_settings)
    app.router.add_get("/api/pricelist/{user_id}", api_pricelist)
    app.router.add_get("/api/templates/{user_id}", api_templates_list)
    app.router.add_post("/api/templates/add", api_templates_add)
    app.router.add_post("/api/templates/update", api_templates_update)
    app.router.add_delete("/api/templates/{id}", api_templates_delete)
    app.router.add_get("/api/chats", api_monitored_chats)
    app.router.add_get("/api/predefined_chats", api_predefined_chats)
    app.router.add_get("/api/analytics", api_analytics)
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
    app.router.add_delete("/api/requests/saved/{id}", api_requests_delete)
    app.router.add_post("/api/requests/send", api_requests_send)

    runner = web.AppRunner(app)
    await runner.setup()

    # HTTPS на порту 443
    try:
        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(SSL_CERT, SSL_KEY)
        site = web.TCPSite(runner, "0.0.0.0", 443, ssl_context=ssl_context)
        await site.start()
        logger.info("🌐 Web App server listening on port 443 (HTTPS)")
    except Exception as e:
        logger.warning(f"HTTPS failed ({e}), falling back to HTTP port {WEBAPP_PORT}")
        site = web.TCPSite(runner, "0.0.0.0", WEBAPP_PORT)
        await site.start()
        logger.info(f"🌐 Web App server listening on port {WEBAPP_PORT} (HTTP)")

    # Держим сервер живым
    while True:
        await __import__("asyncio").sleep(3600)
