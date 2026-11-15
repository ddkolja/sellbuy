import sqlite3

conn = sqlite3.connect('/root/sellbuybot/database.db')
for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE name LIKE '%markup%' OR name LIKE '%rounding%'"):
    print(name)
    print(conn.execute(f'SELECT * FROM "{name}"').fetchall()[:50])
