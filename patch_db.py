with open('/root/sellbuybot/database.py', 'r') as f:
    text = f.read()

old_query = """SELECT DISTINCT brand, product, model, storage FROM request_history
               WHERE user_id=? ORDER BY MAX(used_at) DESC LIMIT 100"""
new_query = """SELECT brand, product, model, storage FROM request_history
               WHERE user_id=? GROUP BY brand, product, model, storage ORDER BY MAX(used_at) DESC LIMIT 100"""

if old_query in text:
    text = text.replace(old_query, new_query)
    with open('/root/sellbuybot/database.py', 'w') as f:
        f.write(text)
    print("Database SQL patched.")
else:
    print("Query not found or already patched.")
