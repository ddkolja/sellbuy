"""Only the requested shop account and configured admins may read supplier sources."""
from types import SimpleNamespace


class MainReader:
    def __init__(self, client):
        self.client = client

    @staticmethod
    def wrap(message):
        if not message:
            return None
        doc = getattr(message, 'document', None)
        return SimpleNamespace(
            id=message.id, date=message.date, edit_date=getattr(message, 'edit_date', None),
            message=getattr(message, 'text', None) or getattr(message, 'caption', None) or '',
            file=SimpleNamespace(name=getattr(doc, 'file_name', None), id=getattr(doc, 'file_unique_id', None)) if doc else None,
            original=message,
        )

    async def iter_messages(self, chat_id, limit):
        yielded = False
        try:
            async for message in self.client.get_chat_history(chat_id, limit=limit):
                yielded = True
                yield self.wrap(message)
        except Exception as error:
            if yielded or type(error).__name__ not in ('ChannelInvalid', 'PeerIdInvalid'):
                raise
            # Rebuild the existing account's peer cache; never join a new chat.
            async for _ in self.client.get_dialogs():
                pass
            async for message in self.client.get_chat_history(chat_id, limit=limit):
                yield self.wrap(message)

    async def get_messages(self, chat_id, ids):
        message = await self.client.get_messages(chat_id, ids)
        return self.wrap(message)

    async def download_media(self, message, file=bytes):
        buffer = await self.client.download_media(message.original, in_memory=True)
        return buffer.getvalue() if hasattr(buffer, 'getvalue') else buffer


async def select_readers(helpers, primary, veranda_uid, admin_ids):
    """Validate real Telegram identity, never trust a session filename as identity."""
    admins = set(admin_ids)
    selected = {}
    for client in helpers.values():
        try:
            me = await client.get_me()
        except Exception:
            continue
        if me.id == veranda_uid or me.id in admins:
            selected.setdefault(me.id, client)
    me = getattr(primary, 'me', None)
    if me and (me.id == veranda_uid or me.id in admins):
        selected.setdefault(me.id, MainReader(primary))
    order = ([veranda_uid] if veranda_uid in selected else []) + [uid for uid in selected if uid != veranda_uid]
    return {uid: selected[uid] for uid in order}
