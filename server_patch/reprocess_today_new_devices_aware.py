import asyncio
from datetime import datetime
import sqlite3
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, "/root/sellbuybot")

from config import PARSER_TZ
from parser_module import process_parser_message


PATTERNS = (
    "%iphone 18%",
    "%iphone18%",
    "%pixel 11%",
    "%iphone duo%",
    "%airpods 5%",
    "%watch series 12%",
    "%watch ultra 4%",
    "%pixel watch 5%",
    "%pixel tag%",
)


def aware_timestamp(value: str) -> str:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=ZoneInfo(PARSER_TZ))
    return stamp.isoformat()


async def main() -> None:
    db = sqlite3.connect("/root/sellbuybot/database.db")
    where = " OR ".join("lower(raw_text) LIKE ?" for _ in PATTERNS)
    rows = db.execute(
        f"""
        SELECT chat_id, created_at, raw_text
        FROM listings
        WHERE created_at >= '2026-09-19T00:00:00'
          AND lower(msg_type) = 'wts'
          AND ({where})
        ORDER BY created_at ASC
        """,
        PATTERNS,
    ).fetchall()
    db.close()

    seen = set()
    updated = 0
    processed = 0
    for chat_id, created_at, raw_text in rows:
        if not raw_text or raw_text in seen:
            continue
        seen.add(raw_text)
        updated += await process_parser_message(
            raw_text,
            "Realtime — новые устройства",
            int(chat_id),
            confirmed_at=aware_timestamp(created_at),
        )
        processed += 1

    print({
        "messages_processed": processed,
        "items_updated": updated,
        "destination": "local database only",
    })


asyncio.run(main())
