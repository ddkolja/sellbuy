import sqlite3

conn = sqlite3.connect('/root/sellbuybot/database.db')
terms = ('Dyson Corrale', 'JBL PartyBox 330', 'DJI Mic Mini 2', 'Watch Ultra 4',
         'Nintendo Switch 2', 'iPad mini A17', 'Marshall Emberton III',
         'Dyson V15 Detect', 'Dyson Airwrap', 'Dyson Supersonic', 'Benks Knight Air C1')
for term in terms:
    rows = conn.execute('SELECT full_name, supplier_price, updated_at FROM parser_items '
                        'WHERE full_name LIKE ? ORDER BY updated_at DESC LIMIT 3',
                        (f'%{term}%',)).fetchall()
    count = conn.execute('SELECT COUNT(*) FROM parser_items WHERE full_name LIKE ?',
                         (f'%{term}%',)).fetchone()[0]
    print(term, 'rows=', count, 'latest=', rows)
