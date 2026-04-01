"""
Gemini-based fallback classifier.
Вызывается только когда rule-based парсер не смог определить продукт.
Кэширует результаты в памяти чтобы не тратить токены на дубликаты.
"""
import asyncio
import hashlib
import json
import logging
import re

import google.generativeai as genai

from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

# Настройка клиента
_client_ready = False
_model = None

def _setup():
    global _client_ready, _model
    if _client_ready:
        return
    if not GEMINI_API_KEY:
        logger.warning("GEMINI_API_KEY не задан — Gemini fallback отключён")
        return
    genai.configure(api_key=GEMINI_API_KEY)
    _model = genai.GenerativeModel(
        model_name="gemini-2.0-flash",
        generation_config={"temperature": 0, "max_output_tokens": 150},
    )
    _client_ready = True

_setup()

# In-memory кэш: sha1(text) → dict
_cache: dict[str, dict] = {}

_PROMPT = """You are a parser for a Russian electronics Telegram buy/sell channel.
Parse this message and return ONLY valid JSON with these fields:
- "type": "wtb" (want to buy/куплю/ищу), "wts" (want to sell/продам/продаю), "service" (repair/unlock/iCloud/firmware), "other"
- "brand": brand in English (Apple, Samsung, Sony, Google, Canon, Nikon, Dyson, etc.) or ""
- "product": product line in English (iPhone, MacBook Air, MacBook Pro, iPad, AirPods, Galaxy S, Galaxy Z, PlayStation 5, PlayStation 4, DualSense, Pixel, EOS R, EOS DSLR, PowerShot, etc.) or ""
- "model": exact model string (17 Pro Max, Air 13 M4, S25 Ultra, 10 Pro, Slim Digital, etc.) or ""

Rules:
- "Ps 5", "PS5", "ps 5 slim digital" → Sony, PlayStation 5, model: Slim Digital/Slim Disc/Pro/Slim
- "Ps 5 slim digital tb" → Sony, PlayStation 5, Slim Digital
- "Pixel 10 Pro", "Pixel 9" → Google, Pixel, model: 10 Pro / 9
- "Canon Mark 3", "Canon 5D Mark III" → Canon, EOS DSLR, model: 5D Mark III
- "Canon SX740HS", "Canon Sx740" → Canon, PowerShot, model: SX740 HS
- "Canon R5", "EOS R6" → Canon, EOS R, model: R5/R6
- Apple SKU codes (MW0W3, MC6J4, MH6X3, etc.) → identify product from prefix if possible
- Multi-product messages → extract the FIRST or MOST specific product
- Russian text and abbreviations are common (плойка=PlayStation, айфон=iPhone, пиксель=Pixel)
- "куплю", "ищу", "нужен", "wtb" → type=wtb; "продам", "продаю", "в наличии", "wts" → type=wts
- If no buy/sell marker → "other"

Message:
{text}"""

_JSON_RE = re.compile(r'\{[^{}]+\}', re.DOTALL)


async def gemini_enrich(text: str) -> dict | None:
    """
    Возвращает {'brand', 'product', 'model', 'type'} или None если недоступно.
    Использует кэш — повторный вызов с тем же текстом бесплатен.
    """
    if not _client_ready or not _model:
        return None

    key = hashlib.sha1(text.encode()).hexdigest()
    if key in _cache:
        return _cache[key]

    try:
        prompt = _PROMPT.format(text=text[:600])
        response = await asyncio.wait_for(
            asyncio.to_thread(_model.generate_content, prompt),
            timeout=5.0,
        )
        raw = response.text.strip()
        # Вытащить JSON из ответа
        m = _JSON_RE.search(raw)
        if not m:
            return None
        data = json.loads(m.group(0))
        result = {
            "type":    data.get("type", ""),
            "brand":   (data.get("brand") or "").strip(),
            "product": (data.get("product") or "").strip(),
            "model":   (data.get("model") or "").strip(),
        }
        _cache[key] = result
        return result
    except Exception as e:
        logger.debug("Gemini error: %s", e)
        return None


def cache_size() -> int:
    return len(_cache)
