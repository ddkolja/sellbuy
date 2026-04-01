"""Telethon per-user session management."""
import os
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


def _session_path(user_id: int) -> str:
    return os.path.join(SESSIONS_DIR, f"user_{user_id}")


async def get_client(user_id: int) -> TelegramClient | None:
    """Return connected authenticated client, or None if not authorised."""
    path = _session_path(user_id)
    if not os.path.exists(path + ".session"):
        return None
    client = TelegramClient(path, API_ID, API_HASH)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        return None
    return client


async def is_authorised(user_id: int) -> bool:
    path = _session_path(user_id)
    if not os.path.exists(path + ".session"):
        return False
    client = TelegramClient(path, API_ID, API_HASH)
    await client.connect()
    ok = await client.is_user_authorized()
    await client.disconnect()
    return ok


async def start_auth(user_id: int, phone: str) -> dict:
    """Send code to phone. Returns {"ok": True} or {"error": "...", ["wait": N]}."""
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
        del _pending[user_id]
        await client.disconnect()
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
        del _pending[user_id]
        await client.disconnect()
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
