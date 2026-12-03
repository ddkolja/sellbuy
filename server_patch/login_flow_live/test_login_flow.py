"""Проверка одноразового входа без запуска боевого бота."""
import asyncio
import json
import sys
import urllib.parse

sys.path.insert(0, "/tmp/sellbuy-login-20261012")
sys.path.insert(1, "/root/sellbuybot")

from aiohttp import web
from config import ADMIN_IDS, WEBAPP_URL
from webapp_server import (
    api_web_login_claim,
    api_web_login_start,
    approve_web_login,
    verify_web_token,
)


class Request:
    def __init__(self, body=None, origin=True):
        parsed = urllib.parse.urlsplit(WEBAPP_URL)
        self.headers = {"Origin": f"{parsed.scheme}://{parsed.netloc}"} if origin else {}
        self.body = body or {}

    async def json(self):
        return self.body


async def test():
    try:
        await api_web_login_start(Request(origin=False))
    except web.HTTPForbidden:
        pass
    else:
        raise AssertionError("Cross-site login start accepted")

    started = json.loads((await api_web_login_start(Request())).text)
    challenge = started["challenge"]
    secret = started["browser_secret"]
    assert len(challenge) >= 20 and len(secret) >= 30

    body = {"challenge": challenge, "browser_secret": secret}
    try:
        await api_web_login_claim(Request({**body, "browser_secret": "wrong"}))
    except web.HTTPGone:
        pass
    else:
        raise AssertionError("Wrong browser secret accepted")

    pending = await api_web_login_claim(Request(body))
    assert json.loads(pending.text)["status"] == "pending"
    assert not approve_web_login(challenge, 0)
    admin_id = int(next(iter(ADMIN_IDS)))
    assert approve_web_login(challenge, admin_id)

    approved = await api_web_login_claim(Request(body))
    assert json.loads(approved.text)["status"] == "approved"
    cookie = approved.cookies["sb_session"]
    assert cookie["httponly"] and cookie["secure"]
    assert verify_web_token(cookie.value) == admin_id

    try:
        await api_web_login_claim(Request(body))
    except web.HTTPGone:
        pass
    else:
        raise AssertionError("Login claim was reusable")


asyncio.run(test())
print("login flow: OK")
