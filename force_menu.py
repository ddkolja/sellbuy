import urllib.request
import json
import ssl

from config import BOT_TOKEN

TOKEN = BOT_TOKEN
URL = f"https://api.telegram.org/bot{TOKEN}/setMyCommands"

data = {
    "commands": [
        {"command": "start", "description": "Главное меню"},
        {"command": "stop", "description": "Остановить все процессы"},
        {"command": "radar", "description": "Перехват запросов"},
        {"command": "price", "description": "Мои прайсы"},
        {"command": "analytics", "description": "Анализ рынка"},
        {"command": "admin", "description": "Панель администратора"},
        {"command": "stats", "description": "[Admin] Статистика за час"},
        {"command": "log", "description": "[Admin] Последние 20 сообщений"},
        {"command": "restart", "description": "[Admin] Перезапустить бота"},
        {"command": "auth", "description": "Авторизовать Telegram аккаунт"},
        {"command": "logout", "description": "Отозвать авторизацию аккаунта"}
    ]
}

req = urllib.request.Request(URL, data=json.dumps(data).encode('utf-8'), headers={'Content-Type': 'application/json'})
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

try:
    with urllib.request.urlopen(req, context=ctx) as response:
        print("Success:", response.read().decode())
except Exception as e:
    print("Error:", e)
