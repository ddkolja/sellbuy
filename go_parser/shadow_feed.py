"""Best-effort feed of explicitly approved seller posts to the Go shadow parser.

This module never changes catalog items or customer prices. A failed shadow
write cannot interrupt the existing Python parser.
"""

import json
import hashlib
import fcntl
import logging
import os
import asyncio
from pathlib import Path

from database import get_parser_source


FEED_PATH = Path('/var/lib/sellbuy-go-shadow/inbox.jsonl')
logger = logging.getLogger(__name__)


def _append_event(event):
    encoded = (json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    fd = os.open(FEED_PATH, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        view = memoryview(encoded)
        while view:
            view = view[os.write(fd, view):]
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _store_excel_and_append(raw, event):
    digest = hashlib.sha256(raw).hexdigest()
    folder = FEED_PATH.parent / 'excel'
    folder.mkdir(mode=0o2770, exist_ok=True)
    target = folder / f'{digest}.xlsx'
    if not target.exists():
        temp = folder / f'.{digest}.{os.getpid()}.tmp'
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        try:
            view = memoryview(raw)
            while view:
                view = view[os.write(fd, view):]
        finally:
            os.close(fd)
        os.replace(temp, target)
    event['excel_path'] = str(target)
    _append_event(event)


async def emit_approved_message(chat_id, message_id, text, confirmed_at, python_items):
    try:
        source = await get_parser_source(chat_id)
        if not source or source.get('source_type') not in ('new', 'updated'):
            return
        if not text or len(text.encode('utf-8')) > 250_000:
            return
        event = {
            'kind': 'text',
            'chat_id': int(chat_id),
            'message_id': int(message_id or 0),
            'source': source.get('chat_title') or str(chat_id),
            'confirmed_at': str(confirmed_at or ''),
            'text': text,
            'python_items': [
                {'price': int(item.get('price') or 0),
                 'name': str(item.get('product') or '')}
                for item in python_items if item.get('price')
            ],
        }
        await asyncio.to_thread(_append_event, event)
    except Exception as error:
        logger.warning('Go shadow feed unavailable: %s', error)


async def emit_approved_excel(chat_id, message_id, filename, data, confirmed_at, python_items):
    try:
        source = await get_parser_source(chat_id)
        if not source or source.get('source_type') not in ('new', 'updated', 'case_excel'):
            return
        raw = data.getvalue() if hasattr(data, 'getvalue') else bytes(data)
        if not raw or len(raw) > 25_000_000:
            return
        event = {
            'kind': 'excel',
            'case_excel': source.get('source_type') == 'case_excel',
            'chat_id': int(chat_id),
            'message_id': int(message_id or 0),
            'source': source.get('chat_title') or str(chat_id),
            'confirmed_at': str(confirmed_at or ''),
            'python_items': [
                {'price': int(item.get('supplier_price') or item.get('our_price') or 0),
                 'name': str(item.get('full_name') or '')}
                for item in python_items
                if item.get('supplier_price') or item.get('our_price')
            ],
        }
        await asyncio.to_thread(_store_excel_and_append, raw, event)
    except Exception as error:
        logger.warning('Go shadow Excel feed unavailable: %s', error)
