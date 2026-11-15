import sqlite3
db=sqlite3.connect('/root/sellbuybot/database.db')
db.row_factory=sqlite3.Row
for r in db.execute("""select full_name,supplier_price,updated_at,supplier from parser_items
where lower(full_name) like '%iphone 18%' and (
lower(full_name) like '%все цвета%' or lower(full_name) like '%black 512gb сим%'
)
order by updated_at desc"""):
 print(dict(r))
