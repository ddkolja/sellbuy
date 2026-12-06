import json
import sys
import urllib.request

sys.path.insert(0, "/root/sellbuybot")

from config import ADMIN_IDS
from webapp_server import make_web_token


if not ADMIN_IDS:
    raise RuntimeError("ADMIN_IDS is empty")

token = make_web_token(int(ADMIN_IDS[0]), ttl=300)
request = urllib.request.Request(
    "http://127.0.0.1:9443/api/parser/reparse",
    data=json.dumps({"chat_ids": []}).encode("utf-8"),
    headers={"Content-Type": "application/json", "X-Auth-Token": token},
    method="POST",
)
with urllib.request.urlopen(request, timeout=55) as response:
    print(response.read().decode("utf-8"))
