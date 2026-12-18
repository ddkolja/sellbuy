"""Загрузка профилей клиентов в таблицу crm_clients базы панели (database.db).

    python tools/import_clients_to_panel.py [--db database.db] [--src ~/.sellbuy-clients/clients.db]

Заметки (note), уже внесённые в панели, при повторной загрузке сохраняются.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clients_api import SCHEMA  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--db", default="database.db")
ap.add_argument("--src", default=str(Path.home() / ".sellbuy-clients" / "clients.db"))
a = ap.parse_args()

src = sqlite3.connect(a.src)
dst = sqlite3.connect(a.db)
dst.execute(SCHEMA)
rows = src.execute(
    'select tg_id,имя,username,телефон,роль,стадия,активность,интересы,последний_запрос,'
    'рекомендация,сообщений,первое,последнее,проверить from profiles').fetchall()
dst.executemany(
    "INSERT INTO crm_clients (tg_id,name,username,phone,role,stage,activity,interests,last_query,"
    "referral,messages,first_date,last_date,review) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
    "ON CONFLICT(tg_id) DO UPDATE SET name=excluded.name, username=excluded.username, "
    "phone=excluded.phone, role=excluded.role, stage=excluded.stage, activity=excluded.activity, "
    "interests=excluded.interests, last_query=excluded.last_query, referral=excluded.referral, "
    "messages=excluded.messages, first_date=excluded.first_date, last_date=excluded.last_date, "
    "review=excluded.review, updated_at=CURRENT_TIMESTAMP", rows)
dst.commit()
print(f"Загружено клиентов: {len(rows)} → {a.db}")
