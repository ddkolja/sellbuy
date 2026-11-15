"""Persistent, atomic status for price requests shared by all recipients."""

import os
import sqlite3
from datetime import datetime, timezone


class SharedRequests:
    def __init__(self, path):
        self.path = path
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS requests (
                    id TEXT PRIMARY KEY,
                    customer_id INTEGER NOT NULL,
                    item TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    responder_id INTEGER,
                    responder_name TEXT,
                    answer TEXT,
                    answered_at TEXT
                );
                CREATE TABLE IF NOT EXISTS deliveries (
                    request_id TEXT NOT NULL,
                    recipient_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    PRIMARY KEY (request_id, recipient_id)
                );
            """)
        os.chmod(path, 0o600)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def create(self, request_id, customer_id, item):
        with self._connect() as db:
            db.execute("INSERT INTO requests (id, customer_id, item) VALUES (?, ?, ?)",
                       (request_id, customer_id, item))

    def create_if_absent(self, request_id, customer_id, item):
        with self._connect() as db:
            db.execute("INSERT OR IGNORE INTO requests (id, customer_id, item) VALUES (?, ?, ?)",
                       (request_id, customer_id, item))

    def add_delivery(self, request_id, recipient_id, message_id):
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO deliveries VALUES (?, ?, ?)",
                       (request_id, recipient_id, message_id))

    def get(self, request_id):
        with self._connect() as db:
            row = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            return dict(row) if row else None

    def deliveries(self, request_id):
        with self._connect() as db:
            return [(r[0], r[1]) for r in db.execute(
                "SELECT recipient_id, message_id FROM deliveries WHERE request_id=?", (request_id,))]

    def claim(self, request_id, responder_id):
        """Exactly one manager can begin delivery, including across processes."""
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE requests SET status='sending', responder_id=? "
                "WHERE id=? AND status='open'",
                (responder_id, request_id),
            )
            return cursor.rowcount == 1

    def complete(self, request_id, responder_name, answer):
        with self._connect() as db:
            db.execute(
                "UPDATE requests SET status='answered', responder_name=?, answer=?, "
                "answered_at=? WHERE id=? AND status='sending'",
                (responder_name, answer, datetime.now(timezone.utc).isoformat(), request_id),
            )

    def uncertain(self, request_id):
        # Telegram may have accepted a message even when the HTTP response fails.
        # Keep the claim so a second manager cannot accidentally send it again.
        with self._connect() as db:
            db.execute("UPDATE requests SET status='uncertain' WHERE id=? AND status='sending'",
                       (request_id,))
