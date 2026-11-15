"""Telethon per-user session management."""
import os
import sqlite3
from telethon import TelegramClient
from telethon.errors import (
    SessionPasswordNeededError, PhoneCodeInvalidError, PasswordHashInvalidError,
    FloodWaitError, PhoneCodeExpiredError,
)
from config import API_ID, API_HASH

SESSIONS_DIR = "sessions"
os.makedirs(SESSIONS_DIR, exist_ok=True)

# In-memory pending auth states: user_id -> {"client", "phone", "phone_code_hash"}
_pending: dict[int, dict] = {}

# Pause background clients before touching the same Telegram session file.
_auth_starting: set[int] = set()


def _exclusive_auth_start(function):
    from functools import wraps
    @wraps(function)
    async def wrapped(user_id, *args, **kwargs):
        if user_id in _auth_starting:
            return {"error": "auth_in_progress"}
        _auth_starting.add(user_id)
        try:
            import sys
            for name in ('__main__', 'main'):
                module = sys.modules.get(name)
                if module is not None and hasattr(module, '_helper_lock'):
                    async with module._helper_lock:
                        client = module._helper_clients.pop(user_id, None)
                        module._helper_warm.discard(user_id)
                        if client is not None:
                            await client.disconnect()
                    break
            return await function(user_id, *args, **kwargs)
        finally:
            _auth_starting.discard(user_id)
    return wrapped



def _session_path(user_id: int) -> str:
    return os.path.join(SESSIONS_DIR, f"user_{user_id}")


async def _matches_account(client, user_id: int) -> bool:
    me = await client.get_me()
    return me is not None and me.id == user_id


async def _verify_account(client, user_id: int) -> None:
    if not await _matches_account(client, user_id):
        await client.disconnect()
        raise ValueError("Вход выполнен другим аккаунтом Telegram. Подключите тот же аккаунт, которым открыт бот.")


async def get_client(user_id: int) -> TelegramClient | None:
    """Return connected authenticated client, or None if not authorised."""
    path = _session_path(user_id)
    if not os.path.exists(path + ".session"):
        return None
    client = TelegramClient(path, API_ID, API_HASH)
    await client.connect()
    if not await client.is_user_authorized() or not await _matches_account(client, user_id):
        await client.disconnect()
        return None
    return client


async def is_authorised(user_id: int) -> bool:
    # Reuse the live client rather than opening the same SQLite session twice.
    import sys
    for name in ('main', '__main__'):
        module = sys.modules.get(name)
        client = getattr(module, '_helper_clients', {}).get(user_id)
        if client is not None:
            try:
                return await client.is_user_authorized() and await _matches_account(client, user_id)
            except Exception:
                return False
    path = _session_path(user_id)
    if not os.path.exists(path + ".session"):
        return False
    client = TelegramClient(path, API_ID, API_HASH)
    try:
        await client.connect()
        return await client.is_user_authorized() and await _matches_account(client, user_id)
    except Exception:
        return False
    finally:
        await client.disconnect()


@_exclusive_auth_start
async def start_auth(user_id: int, phone: str) -> dict:
    """Send code to phone. Returns {"ok": True} or {"error": "...", ["wait": N]}."""
    await cancel_qr(user_id)
    path = _session_path(user_id)
    # Cancel any leftover pending auth
    if user_id in _pending:
        try:
            await _pending[user_id]["client"].disconnect()
        except Exception:
            pass
        del _pending[user_id]

    client = TelegramClient(path, API_ID, API_HASH)
    await client.connect()
    try:
        result = await client.send_code_request(phone)
        _pending[user_id] = {
            "client": client,
            "phone": phone,
            "phone_code_hash": result.phone_code_hash,
        }
        return {"ok": True}
    except FloodWaitError as e:
        await client.disconnect()
        return {"error": "flood_wait", "wait": e.seconds}
    except Exception as e:
        await client.disconnect()
        return {"error": str(e)}


async def complete_auth(user_id: int, code: str) -> dict:
    """Sign in with code. Returns {"ok":True}, {"status":"2fa_needed"}, or {"error":"..."}."""
    if user_id not in _pending:
        return {"error": "no_pending"}
    p = _pending[user_id]
    client: TelegramClient = p["client"]
    try:
        await client.sign_in(phone=p["phone"], code=code, phone_code_hash=p["phone_code_hash"])
        await _verify_account(client, user_id)
        await client.disconnect()
        del _pending[user_id]
        return {"ok": True}
    except SessionPasswordNeededError:
        return {"status": "2fa_needed"}
    except PhoneCodeInvalidError:
        return {"error": "invalid_code"}
    except PhoneCodeExpiredError:
        return {"error": "code_expired"}
    except FloodWaitError as e:
        return {"error": "flood_wait", "wait": e.seconds}
    except Exception as e:
        return {"error": str(e)}


async def complete_auth_2fa(user_id: int, password: str) -> dict:
    """Sign in with 2FA password. Returns {"ok":True} or {"error":"..."}."""
    if user_id not in _pending:
        return {"error": "no_pending"}
    p = _pending[user_id]
    client: TelegramClient = p["client"]
    try:
        await client.sign_in(password=password)
        await _verify_account(client, user_id)
        await client.disconnect()
        del _pending[user_id]
        return {"ok": True}
    except PasswordHashInvalidError:
        return {"error": "invalid_password"}
    except FloodWaitError as e:
        return {"error": "flood_wait", "wait": e.seconds}
    except Exception as e:
        return {"error": str(e)}


async def revoke_session(user_id: int):
    """Log out and delete session file."""
    path = _session_path(user_id)
    if os.path.exists(path + ".session"):
        client = TelegramClient(path, API_ID, API_HASH)
        try:
            await client.connect()
            if await client.is_user_authorized():
                await client.log_out()
        except Exception:
            pass
        finally:
            await client.disconnect()
        try:
            os.remove(path + ".session")
        except Exception:
            pass
    if user_id in _pending:
        try:
            await _pending[user_id]["client"].disconnect()
        except Exception:
            pass
        del _pending[user_id]


# ═══════════════════════════════════════════════════════════════
# QR-вход — как «Подключить устройство» в Telegram Desktop.
# Пользователь ничего не вводит: сканирует QR камерой из
# «Настройки → Устройства → Подключить устройство».
# ═══════════════════════════════════════════════════════════════

import asyncio as _asyncio

# user_id -> {"client", "qr", "status", "url", "error", "task"}
_pending_qr: dict[int, dict] = {}


async def cancel_qr(user_id: int) -> None:
    """Отменяет незавершённый QR-вход."""
    entry = _pending_qr.pop(user_id, None)
    if not entry:
        return
    task = entry.get("task")
    if task and not task.done():
        task.cancel()
    client = entry.get("client")
    if client:
        try:
            await client.disconnect()
        except Exception:
            pass


@_exclusive_auth_start
async def start_qr_auth(user_id: int) -> dict:
    """Начинает QR-вход. Возвращает {"status":"waiting","url":...}."""
    await cancel_qr(user_id)
    # Обычная авторизация по телефону в процессе — не мешаем
    if user_id in _pending:
        try:
            await _pending[user_id]["client"].disconnect()
        except Exception:
            pass
        del _pending[user_id]

    path = _session_path(user_id)
    client = TelegramClient(path, API_ID, API_HASH)
    await client.connect()
    if await client.is_user_authorized():
        matches = await _matches_account(client, user_id)
        await client.disconnect()
        if not matches:
            return {"status": "error", "error": "Подключён другой аккаунт Telegram. Отключите его в разделе авторизации и войдите аккаунтом, которым открыт бот."}
        return {"status": "already_authorized"}

    try:
        qr = await client.qr_login()
    except Exception as e:
        await client.disconnect()
        return {"status": "error", "error": str(e)}

    entry = {"client": client, "qr": qr, "status": "waiting",
             "url": qr.url, "error": None, "task": None}
    _pending_qr[user_id] = entry

    async def _waiter():
        while True:
            try:
                await qr.wait(30)
                await _verify_account(client, user_id)
                entry["status"] = "done"
                try:
                    await client.disconnect()
                except Exception:
                    pass
                return
            except _asyncio.TimeoutError:
                # QR-токен живёт ~30 сек — обновляем и продолжаем ждать
                try:
                    await qr.recreate()
                    entry["url"] = qr.url
                except Exception as e:
                    entry["status"] = "error"
                    entry["error"] = str(e)
                    return
            except SessionPasswordNeededError:
                entry["status"] = "password_needed"
                return
            except _asyncio.CancelledError:
                return
            except Exception as e:
                entry["status"] = "error"
                entry["error"] = str(e)
                return

    entry["task"] = _asyncio.create_task(_waiter())
    return {"status": "waiting", "url": qr.url}


async def qr_status(user_id: int) -> dict:
    """Текущий статус QR-входа (для поллинга фронтом)."""
    entry = _pending_qr.get(user_id)
    if not entry:
        return {"status": "none"}
    out = {"status": entry["status"]}
    if entry["status"] == "waiting":
        out["url"] = entry["url"]
    if entry["status"] == "error":
        out["error"] = entry.get("error") or "unknown"
    if entry["status"] == "done":
        _pending_qr.pop(user_id, None)
    return out


async def qr_2fa(user_id: int, password: str) -> dict:
    """Завершает QR-вход облачным паролем (2FA)."""
    entry = _pending_qr.get(user_id)
    if not entry or entry["status"] != "password_needed":
        return {"error": "no_pending"}
    client: TelegramClient = entry["client"]
    try:
        await client.sign_in(password=password)
        await _verify_account(client, user_id)
        entry["status"] = "done"
        try:
            await client.disconnect()
        except Exception:
            pass
        _pending_qr.pop(user_id, None)
        return {"ok": True}
    except PasswordHashInvalidError:
        return {"error": "invalid_password"}
    except FloodWaitError as e:
        return {"error": "flood_wait", "wait": e.seconds}
    except Exception as e:
        return {"error": str(e)}
