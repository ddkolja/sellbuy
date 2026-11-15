import asyncio
import sqlite3
import sys

sys.path.insert(0, "/root/sellbuybot")

from parser_module import process_parser_message, run_export


PATTERNS = (
    "%pixel 11%",
    "%iphone duo%",
    "%airpods 5%",
    "%watch series 12%",
    "%watch ultra 4%",
    "%pixel watch 5%",
    "%pixel tag%",
)


async def main() -> None:
    db = sqlite3.connect("/root/sellbuybot/database.db")
    where = " OR ".join("lower(raw_text) LIKE ?" for _ in PATTERNS)
    rows = db.execute(
        f"""
        SELECT chat_id, created_at, raw_text
        FROM listings
        WHERE created_at >= '2026-09-18T00:00:00'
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
            "Новые устройства — свежие продажи",
            int(chat_id),
            confirmed_at=created_at,
        )
        processed += 1

    ok, message = await run_export("markup")
    print({
        "messages_processed": processed,
        "items_updated": updated,
        "markup_export_ok": ok,
        "markup_export_message": message,
    })


asyncio.run(main())
