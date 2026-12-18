"""Раздел «Клиенты» веб-панели: список клиентов с сегментами и заметками.

Данные — персональные, поэтому всё только для владельца (role == admin).
Таблица crm_clients заполняется tools/import_clients_to_panel.py.
"""
import aiosqlite
from aiohttp import web

DB = "database.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS crm_clients (
    tg_id INTEGER PRIMARY KEY,
    name TEXT DEFAULT '', username TEXT DEFAULT '', phone TEXT DEFAULT '',
    role TEXT DEFAULT '', stage TEXT DEFAULT '', activity TEXT DEFAULT '',
    interests TEXT DEFAULT '', last_query TEXT DEFAULT '',
    referral INTEGER DEFAULT 0, messages INTEGER DEFAULT 0,
    first_date TEXT DEFAULT '', last_date TEXT DEFAULT '',
    review INTEGER DEFAULT 0, note TEXT DEFAULT '',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


def _admin_only(request: web.Request):
    if request.get("role") != "admin":
        return web.json_response({"error": "forbidden", "detail": "Раздел доступен только владельцу."},
                                 status=403)
    return None


async def api_clients(request: web.Request) -> web.Response:
    """GET /api/clients — все клиенты и сводка."""
    denied = _admin_only(request)
    if denied:
        return denied
    async with aiosqlite.connect(DB) as db:
        await db.execute(SCHEMA)
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT tg_id,name,username,phone,role,stage,activity,interests,last_query,"
            "referral,messages,first_date,last_date,review,note FROM crm_clients "
            "ORDER BY last_date DESC")
        rows = [dict(r) for r in await cur.fetchall()]
    real = [r for r in rows if r["role"] == "клиент"]
    summary = {
        "total": len(rows),
        "clients": len(real),
        "active": sum(1 for r in real if r["activity"].startswith("активный")),
        "bought": sum(1 for r in real if r["stage"] in ("покупал", "постоянный")),
        "dormant": sum(1 for r in real if r["activity"].startswith("спящий")),
        "review": sum(1 for r in rows if r["review"]),
    }
    return web.json_response({"clients": rows, "summary": summary})


async def api_client_note(request: web.Request) -> web.Response:
    """POST /api/clients/note {tg_id, note} — заметка о клиенте."""
    denied = _admin_only(request)
    if denied:
        return denied
    try:
        body = await request.json()
        tg_id = int(body["tg_id"])
        note = str(body.get("note", ""))[:2000]
    except Exception:
        return web.json_response({"ok": False, "error": "bad request"}, status=400)
    async with aiosqlite.connect(DB) as db:
        await db.execute(SCHEMA)
        cur = await db.execute("UPDATE crm_clients SET note=? WHERE tg_id=?", (note, tg_id))
        await db.commit()
    return web.json_response({"ok": cur.rowcount > 0})


def register(app: web.Application) -> None:
    app.router.add_get("/api/clients", api_clients)
    app.router.add_post("/api/clients/note", api_client_note)
