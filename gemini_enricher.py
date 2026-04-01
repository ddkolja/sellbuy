"""
Фоновый Gemini enricher для parser_items.
Работает в background — не блокирует основной парсинг.
Периодически берёт items с needs_enrichment=True и обогащает через Gemini.
"""
import asyncio
import logging
from gemini_classifier import gemini_enrich

logger = logging.getLogger(__name__)

_running = False


async def enrich_pending_items(batch_size: int = 10, delay_between: float = 1.0):
    """Обогащает items, помеченные needs_enrichment=True в БД."""
    try:
        from database import get_items_needing_enrichment, update_enriched_item
    except ImportError:
        logger.warning("[ENRICHER] database module not available")
        return 0

    items = await get_items_needing_enrichment(limit=batch_size)
    if not items:
        return 0

    enriched_count = 0
    for item in items:
        sku = item.get('sku', '')
        full_name = item.get('full_name', '')
        if not full_name:
            continue

        try:
            result = await gemini_enrich(full_name)
            if result and result.get('brand'):
                await update_enriched_item(
                    sku=sku,
                    brand=result.get('brand', ''),
                    product=result.get('product', ''),
                    category=result.get('type', '') or item.get('category', ''),
                )
                enriched_count += 1
                logger.info(f"[ENRICHER] Enriched {sku}: {result.get('brand')}/{result.get('product')}")
        except Exception as e:
            logger.debug(f"[ENRICHER] Error enriching {sku}: {e}")

        # Не спамим API
        await asyncio.sleep(delay_between)

    return enriched_count


async def enricher_loop(interval_seconds: int = 60):
    """Фоновый цикл обогащения. Запускается один раз при старте бота."""
    global _running
    if _running:
        return
    _running = True
    logger.info("[ENRICHER] Background enricher started")

    while True:
        try:
            count = await enrich_pending_items()
            if count > 0:
                logger.info(f"[ENRICHER] Enriched {count} items this cycle")
        except Exception as e:
            logger.error(f"[ENRICHER] Loop error: {e}")

        await asyncio.sleep(interval_seconds)


def start_enricher(loop=None):
    """Запустить enricher loop в фоне."""
    if loop is None:
        loop = asyncio.get_event_loop()
    loop.create_task(enricher_loop())
