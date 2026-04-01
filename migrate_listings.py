#!/usr/bin/env python3
"""
Re-classify all existing listings in DB with the improved classifier.
Fixes: brands, models, types (wtb/wts), prices, marks spam.
Run once: python3 migrate_listings.py
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aiosqlite
from main import classify_message

DB = "database.db"

async def migrate():
    async with aiosqlite.connect(DB) as db:
        db.row_factory = aiosqlite.Row

        cursor = await db.execute(
            "SELECT id, raw_text FROM listings ORDER BY id"
        )
        rows = await cursor.fetchall()
        total = len(rows)
        print(f"Total listings: {total}")

        updated = 0
        marked_spam = 0
        deleted_short = 0

        for row in rows:
            rid = row["id"]
            raw = row["raw_text"] or ""

            # Delete very short / empty
            if len(raw.strip()) < 3:
                await db.execute("DELETE FROM listings WHERE id=?", (rid,))
                deleted_short += 1
                continue

            result = classify_message(raw)

            if result.get("is_spam") or result.get("msg_type") in ("spam", "ads"):
                await db.execute(
                    "UPDATE listings SET is_spam=1 WHERE id=?", (rid,)
                )
                marked_spam += 1
                continue

            msg_type = result["msg_type"]  # "wtb", "wts", "other", "ads"
            brand     = result.get("brand") or ""
            product   = result.get("product") or ""
            model     = result.get("model") or ""
            price     = result.get("price") or 0

            await db.execute(
                """UPDATE listings
                   SET msg_type=?, brand=?, product=?, model=?, price=?, is_spam=0
                   WHERE id=?""",
                (msg_type, brand, product, model, price, rid),
            )
            updated += 1

            if updated % 500 == 0:
                print(f"  ... {updated}/{total} processed")

        await db.commit()

    print(f"\nDone.")
    print(f"  Updated:      {updated}")
    print(f"  Marked spam:  {marked_spam}")
    print(f"  Deleted short:{deleted_short}")
    print(f"  Total rows:   {total}")

if __name__ == "__main__":
    asyncio.run(migrate())
