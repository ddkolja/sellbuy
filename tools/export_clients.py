"""Выгрузка клиентов из папки Telegram (по умолчанию «Клиенты») — только чтение.

Ничего не отправляет и не меняет в аккаунте. Читает состав папки и историю
личных диалогов, складывает в локальную SQLite вне репозитория:
    ~/.sellbuy-clients/clients.db   (персональные данные, в git не попадают)
Сессия отдельная (~/.sellbuy-clients/veranda.session), рабочие сессии
сервера не трогаем: копия живой сессии убила бы её (AuthKeyDuplicated).

Запуск (первый раз спросит телефон и код из Telegram):
    .venv-mac/bin/python tools/export_clients.py   (ключи в ~/.sellbuy-clients/.env) [--folder Клиенты] [--limit 500]
"""
import argparse
import asyncio
import os
import sqlite3
from pathlib import Path

from telethon import TelegramClient, functions, types, utils

HOME = Path.home() / ".sellbuy-clients"
HOME.mkdir(mode=0o700, exist_ok=True)
_env = HOME / ".env"  # API_ID=... / API_HASH=... (ключи аккаунта veranda_by39)
if _env.exists():
    for line in _env.read_text().splitlines():
        k, sep, v = line.partition("=")
        if sep and k.strip() and not k.lstrip().startswith("#"):
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    tg_id INTEGER PRIMARY KEY, name TEXT, username TEXT, phone TEXT,
    first_msg TEXT, last_msg TEXT, msgs_in INTEGER, msgs_out INTEGER,
    exported_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
    tg_id INTEGER, msg_id INTEGER, date TEXT, outgoing INTEGER, text TEXT,
    PRIMARY KEY (tg_id, msg_id)
);
"""


def title_text(t) -> str:
    return getattr(t, "text", t) or ""


async def main(folder: str, limit: int):
    db = sqlite3.connect(HOME / "clients.db")
    os.chmod(HOME / "clients.db", 0o600)
    db.executescript(SCHEMA)

    client = TelegramClient(str(HOME / "veranda"), API_ID, API_HASH)
    await client.start()
    me = await client.get_me()
    print(f"Аккаунт: {me.first_name} @{me.username} id={me.id}")

    res = await client(functions.messages.GetDialogFiltersRequest())
    filters = [f for f in getattr(res, "filters", res)
               if isinstance(f, types.DialogFilter)]
    print("Папки:", [title_text(f.title) for f in filters])
    flt = next((f for f in filters if title_text(f.title).strip().lower() == folder.lower()), None)
    if not flt:
        raise SystemExit(f"Папка «{folder}» не найдена")

    # Состав папки: явные include_peers + динамические правила (контакты и т.п.)
    peers = {}
    for p in list(flt.pinned_peers) + list(flt.include_peers):
        if isinstance(p, types.InputPeerUser):
            peers[p.user_id] = None
    excluded = {p.user_id for p in flt.exclude_peers if isinstance(p, types.InputPeerUser)}
    async for d in client.iter_dialogs():
        e = d.entity
        if not isinstance(e, types.User) or e.bot or e.is_self or e.id in excluded:
            continue
        by_rule = ((flt.contacts and e.contact) or (flt.non_contacts and not e.contact))
        if e.id in peers or by_rule:
            peers[e.id] = e
    print(f"В папке «{folder}» личных диалогов: {len(peers)}")

    for n, uid in enumerate(peers, 1):
        try:
            ent = peers[uid] or await client.get_entity(uid)
        except Exception as ex:  # пользователь удалён/недоступен
            print(f"  пропуск {uid}: {ex}")
            continue
        rows, mi, mo, first, last = [], 0, 0, None, None
        async for m in client.iter_messages(ent, limit=limit):
            first = m.date if first is None or m.date < first else first
            last = m.date if last is None or m.date > last else last
            mo, mi = (mo + 1, mi) if m.out else (mo, mi + 1)
            if m.message:
                rows.append((uid, m.id, m.date.isoformat(), int(m.out), m.message))
        db.executemany("INSERT OR REPLACE INTO messages VALUES (?,?,?,?,?)", rows)
        db.execute(
            "INSERT OR REPLACE INTO clients (tg_id,name,username,phone,first_msg,last_msg,msgs_in,msgs_out)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (uid, utils.get_display_name(ent), ent.username, ent.phone,
             first and first.isoformat(), last and last.isoformat(), mi, mo))
        db.commit()
        print(f"  [{n}/{len(peers)}] {utils.get_display_name(ent)}: {mi} вх / {mo} исх")
    await client.disconnect()
    print(f"Готово: {HOME / 'clients.db'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default="Клиенты")
    ap.add_argument("--limit", type=int, default=500, help="сообщений на диалог")
    a = ap.parse_args()
    asyncio.run(main(a.folder, a.limit))
