from datetime import datetime
from pathlib import Path
import shutil
import sqlite3


db_path = Path("/root/sellbuybot/database.db")
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
backup = Path(f"/root/sellbuybot-backups/new-device-timestamps-{stamp}")
backup.mkdir(parents=True, exist_ok=True)
shutil.copy2(db_path, backup / "database.db")

patterns = (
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
where = " OR ".join("lower(full_name) LIKE ?" for _ in patterns)

db = sqlite3.connect(db_path)
cur = db.execute(
    f"""
    UPDATE parser_items
    SET updated_at = updated_at || '+03:00'
    WHERE updated_at LIKE '2026-09-19T%'
      AND length(updated_at) BETWEEN 19 AND 26
      AND instr(substr(updated_at, 20), '+') = 0
      AND substr(updated_at, -1) != 'Z'
      AND ({where})
    """,
    patterns,
)
db.commit()
db.close()

print(f"Normalized {cur.rowcount} confirmed timestamps. Backup: {backup}")
