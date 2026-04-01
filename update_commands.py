import asyncio
import os
import sys

# Добавляем корневую папку в sys.path, чтобы работал импорт из config
sys.path.append("/Users/nikolai/Coding/Antigravity/sellbuybot")

from aiogram import Bot
from aiogram.types import BotCommand
from config import BOT_TOKEN

async def force_update_commands():
    print(f"Connecting to bot API...")
    bot = Bot(token=BOT_TOKEN)
    commands = [
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="stop", description="Остановить все процессы"),
        BotCommand(command="radar", description="Перехват запросов"),
        BotCommand(command="price", description="Мои прайсы"),
        BotCommand(command="analytics", description="Анализ рынка"),
        BotCommand(command="admin", description="Панель администратора"),
        BotCommand(command="stats", description="[Admin] Статистика за час"),
        BotCommand(command="log", description="[Admin] Последние 20 сообщений"),
        BotCommand(command="restart", description="[Admin] Перезапустить бота"),
        BotCommand(command="auth", description="Авторизовать Telegram аккаунт"),
        BotCommand(command="logout", description="Отозвать авторизацию аккаунта"),
    ]
    
    await bot.set_my_commands(commands)
    print("Commands successfully updated on Telegram servers!")
    await bot.session.close()

if __name__ == "__main__":
    asyncio.run(force_update_commands())
