import asyncio
import sqlite3
import sys

sys.path.insert(0, "/root/sellbuybot")

from parser_module import process_parser_message, run_export


async def main() -> None:
    db = sqlite3.connect("/root/sellbuybot/database.db")
    rows = db.execute(
        """
        SELECT chat_id, created_at, raw_text
        FROM listings
        WHERE created_at >= '2026-09-19T00:00:00'
          AND lower(msg_type) = 'wts'
          AND (lower(raw_text) LIKE '%iphone 18%' OR lower(raw_text) LIKE '%iphone18%')
        ORDER BY created_at ASC
        """
    ).fetchall()
    db.close()

    seen = set()
    updated = 0
    processed = 0
    for chat_id, created_at, raw_text in rows:
        if not raw_text or raw_text in seen:
            continue
        seen.add(raw_text)
        supplier = "Горбушка — свежие продажи"
        updated += await process_parser_message(
            raw_text,
            supplier,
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
