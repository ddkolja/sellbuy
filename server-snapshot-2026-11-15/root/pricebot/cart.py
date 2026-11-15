"""Корзина покупателя: лежит в базе, а не в памяти — бота перезапускают часто.

Храним только ключ варианта и количество. Цену не храним сознательно: она
проверяется заново в момент оформления, по действующему прайсу. Корзина,
пролежавшая до завтра, не даст купить по вчерашней цене.
"""
import os
import sqlite3
from datetime import datetime

PATH = '/root/pricebot/cart.sqlite3'
MAX_QUANTITY = 99
MAX_LINES = 40


def _connect():
    db = sqlite3.connect(PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init():
    with _connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS cart (
                user_id     INTEGER NOT NULL,
                variant_key TEXT    NOT NULL,
                quantity    INTEGER NOT NULL,
                updated_at  TEXT    NOT NULL,
                PRIMARY KEY (user_id, variant_key)
            );
            CREATE TABLE IF NOT EXISTS checkout (
                user_id    INTEGER PRIMARY KEY,
                stage      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
    os.chmod(PATH, 0o600)


def _now():
    return datetime.now().isoformat(timespec='seconds')


def add(user_id: int, key: str, step: int = 1) -> int:
    """Добавить вариант и вернуть новое количество (0 — корзина переполнена)."""
    with _connect() as db:
        row = db.execute('SELECT quantity FROM cart WHERE user_id = ? AND variant_key = ?',
                         (user_id, key)).fetchone()
        if row is None:
            full = db.execute('SELECT COUNT(*) FROM cart WHERE user_id = ?',
                              (user_id,)).fetchone()[0] >= MAX_LINES
            if full:
                return 0
            quantity = max(1, min(MAX_QUANTITY, step))
        else:
            quantity = max(1, min(MAX_QUANTITY, row['quantity'] + step))
        db.execute('INSERT INTO cart (user_id, variant_key, quantity, updated_at) '
                   'VALUES (?, ?, ?, ?) ON CONFLICT(user_id, variant_key) '
                   'DO UPDATE SET quantity = excluded.quantity, updated_at = excluded.updated_at',
                   (user_id, key, quantity, _now()))
        return quantity


def change(user_id: int, key: str, step: int) -> int:
    """Прибавить или убавить штуку; на нуле строка уходит из корзины."""
    with _connect() as db:
        row = db.execute('SELECT quantity FROM cart WHERE user_id = ? AND variant_key = ?',
                         (user_id, key)).fetchone()
        if row is None:
            return 0
        quantity = row['quantity'] + step
        if quantity < 1:
            db.execute('DELETE FROM cart WHERE user_id = ? AND variant_key = ?', (user_id, key))
            return 0
        quantity = min(MAX_QUANTITY, quantity)
        db.execute('UPDATE cart SET quantity = ?, updated_at = ? '
                   'WHERE user_id = ? AND variant_key = ?',
                   (quantity, _now(), user_id, key))
        return quantity


def remove(user_id: int, key: str):
    with _connect() as db:
        db.execute('DELETE FROM cart WHERE user_id = ? AND variant_key = ?', (user_id, key))


def lines(user_id: int) -> list:
    """[(ключ, количество)] в порядке добавления."""
    with _connect() as db:
        return [(row['variant_key'], row['quantity']) for row in db.execute(
            'SELECT variant_key, quantity FROM cart WHERE user_id = ? ORDER BY updated_at, rowid',
            (user_id,))]


def count(user_id: int) -> int:
    with _connect() as db:
        return db.execute('SELECT COALESCE(SUM(quantity), 0) FROM cart WHERE user_id = ?',
                          (user_id,)).fetchone()[0]


def clear(user_id: int):
    with _connect() as db:
        db.execute('DELETE FROM cart WHERE user_id = ?', (user_id,))
        db.execute('DELETE FROM checkout WHERE user_id = ?', (user_id,))


def stage(user_id: int) -> str:
    """Где человек находится в оформлении; пусто — не оформляет."""
    with _connect() as db:
        row = db.execute('SELECT stage FROM checkout WHERE user_id = ?', (user_id,)).fetchone()
        return row['stage'] if row else ''


def set_stage(user_id: int, value: str):
    with _connect() as db:
        if value:
            db.execute('INSERT INTO checkout (user_id, stage, updated_at) VALUES (?, ?, ?) '
                       'ON CONFLICT(user_id) DO UPDATE SET stage = excluded.stage, '
                       'updated_at = excluded.updated_at', (user_id, value, _now()))
        else:
            db.execute('DELETE FROM checkout WHERE user_id = ?', (user_id,))
