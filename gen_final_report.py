import sqlite3
import re
import sys
import os

# Добавляем путь к папке бота
sys.path.append('/Users/nikolai/Coding/Antigravity/sellbuybot')
from parser_engine import parse_message

def get_live_data():
    if not os.path.exists('database.db'):
        return 'Error: database.db not found'
    
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    
    # 500 последних позиций
    cursor.execute('SELECT full_name, supplier_price FROM parser_items ORDER BY id DESC LIMIT 500')
    rows = cursor.fetchall()
    conn.close()
    
    report = '# ОТЧЕТ: ЖИВОЙ ПАРСИНГ ИЗ КАНАЛОВ (РЕАЛЬНЫЕ ЧАТЫ)\n\n'
    report += '| № | Содержание (Как будет в МАСТЕР-ТАБЛИЦЕ) | Цена |\n'
    report += '| :--- | :--- | :--- |\n'
    
    for i, row in enumerate(rows, 1):
        name = row[0]
        price = row[1]
        report += f"| {i} | {name} | {price} |\n"
    
    with open('/Users/nikolai/.gemini/antigravity/brain/c0f613d7-b1b8-48b2-acca-126b8f72e923/REAL_CHANNELS_LIVE_TEST.md', 'w') as f:
        f.write(report)
    return f'Captured {len(rows)} items.'

print(get_live_data())
