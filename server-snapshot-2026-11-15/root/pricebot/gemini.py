"""
Модуль интеграции с Gemini AI.
Обрабатывает свободные текстовые запросы пользователей.
"""

import logging
from typing import Optional

import aiohttp

from config import GEMINI_API_KEY, GEMINI_MODEL

logger = logging.getLogger(__name__)

GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
)


async def ask_gemini(
    catalog: str,
    faq_text: str,
    conversation: str,
) -> Optional[str]:
    """
    Отправляет вопрос в Gemini с контекстом каталога и FAQ.

    Возвращает:
        - Текст ответа, если Gemini ответил нормально
        - "MANAGER" если Gemini не знает ответа
        - None если произошла ошибка
    """
    prompt = (
        "Ты — бот-консультант магазина Veranda BY.\n\n"
        f"ТОВАРЫ:\n{catalog}\n\n"
        f"FAQ:\n{faq_text}\n\n"
        f"ДИАЛОГ:\n{conversation}\n\n"
        "ПРАВИЛА:\n"
        "1. НЕ здоровайся повторно.\n"
        "2. Цены ТОЛЬКО из каталога.\n"
        "3. ЗАПРЕЩЕНО придумывать.\n"
        "4. Ответь MANAGER если не знаешь.\n"
        "5. Коротко, с эмодзи, на русском."
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                GEMINI_URL,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    logger.warning(f"Gemini API error {resp.status}: {body[:200]}")
                    return None

                data = await resp.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    return None

                answer = candidates[0]["content"]["parts"][0]["text"].strip()

                if "MANAGER" in answer:
                    return "MANAGER"

                return answer

    except Exception as e:
        logger.error(f"Ошибка Gemini: {e}")
        return None
