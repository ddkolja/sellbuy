import sqlite3

con = sqlite3.connect('/root/sellbuybot/database.db')
for term in ('Dyson Airwrap', 'Dyson Supersonic', 'Dyson V15 Detect',
             'Watch Ultra 4', 'Benks Knight Air C1'):
    print('\n', term)
    rows = con.execute('SELECT DISTINCT full_name, category, brand, supplier_price, updated_at '
                       'FROM parser_items WHERE full_name LIKE ? ORDER BY updated_at DESC LIMIT 40',
                       ('%' + term + '%',)).fetchall()
    for row in rows:
        print(' | '.join(str(v) for v in row))
