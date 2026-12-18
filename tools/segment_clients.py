"""Профили и сегменты клиентов по переписке (локально, без внешних сервисов).

Читает ~/.sellbuy-clients/clients.db, пишет таблицу profiles и
~/.sellbuy-clients/clients_segments.csv. Правила — на словах из переписки;
спорные случаи помечаются флагом review, чтобы владелец проверил вручную.
"""
import csv
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

H = Path.home() / ".sellbuy-clients"
db = sqlite3.connect(H / "clients.db")

CATS = {
    "iPhone": r"iphone|айфон|\b1[5-8]\s?(?:pro|про|max|макс)|17\s?air|\bайфон",
    "iPad": r"ipad|айпад",
    "Mac": r"macbook|макбук|мак\s?про|\bmac\b|ноутбук|\bair\b.{0,6}m[1-9]",
    "Apple Watch": r"apple\s?watch|эппл\s?вотч|\bwatch\b|часы|ultra\s?[2-9]",
    "AirPods/наушники": r"airpods|аирподс|аирпод|эирподс|наушник",
    "Samsung/Android": r"samsung|самсунг|galaxy|pixel|xiaomi|redmi|honor|андроид|\bs2[3-7]\b",
    "Dyson": r"dyson|дайсон|стайлер|\bhs0\d|airwrap|supersonic",
    "Консоли": r"\bps\s?5|playstation|плейстейшн|\bпс\s?5|nintendo|нинтендо|xbox|свич|switch",
    "Гаджеты/прочее": r"ray.?ban|jbl|dji|garmin|алиса|ssd|кабел|блочк|plaud|защит\w+ для камеры",
}
BOUGHT_IN = r"покупал[аи]?|брал[аи]?|купил[аи]?|заказывал[аи]?|ранее у вас|у вас (?:уже )?(?:покупал|брал)|оплатил[аи]?|перевёл|перевел|отправил счет|отправил счёт|заберу|заберет|подъеду|заеду|приеду|приехал"
SELLER = r"продаю|продам|состояние отличное|состояние идеальное|есть кабеля|выкупите"
REFERRAL = r"дал[аи]? (?:ваш|твой) (?:номер|контакт)|рекоменд|посоветовал|за меня .* писал"
GREET = r"с днем рождения|с днём рождения|с праздник|поздравл"

now = datetime.now(timezone.utc)
rows = []
for tg, name, user, phone, first, last, mi, mo in db.execute(
        "select tg_id,name,username,phone,first_msg,last_msg,msgs_in,msgs_out from clients"):
    ms = list(db.execute("select outgoing,text,date from messages where tg_id=? order by date", (tg,)))
    inc = [(t, d) for o, t, d in ms if not o]
    inc_text = "\n".join(t for t, _ in inc)
    cats = {}
    for cat, rx in CATS.items():
        n = len(re.findall(rx, inc_text, re.I))
        if n:
            cats[cat] = n
    top = [c for c, _ in sorted(cats.items(), key=lambda x: -x[1])]
    last_q = ""
    for t, _ in reversed(inc):
        if any(re.search(rx, t, re.I) for rx in CATS.values()):
            last_q = " ".join(t.split())[:110]
            break
    days = (now - datetime.fromisoformat(last)).days if last else None
    bought = bool(re.search(BOUGHT_IN, inc_text, re.I))
    repeat = bool(re.search(r"постоянно|ещё один|еще один|ещё раз|опять|снова|очередной|как (?:мы )?брали", inc_text, re.I))
    seller = bool(re.search(SELLER, inc_text, re.I))
    referral = bool(re.search(REFERRAL, inc_text, re.I))
    greet_only = bool(re.search(GREET, inc_text, re.I)) and not top
    # роль
    if mi == 0 and mo == 0:
        role = "пустой диалог"
    elif seller and not bought:
        role = "продавец/поставщик (проверить)"
    elif greet_only or (not top and mi + mo <= 4 and not bought):
        role = "нет данных"
    else:
        role = "клиент"
    # стадия
    if role != "клиент":
        stage = ""
    elif bought and repeat:
        stage = "постоянный"
    elif bought:
        stage = "покупал"
    elif mi + mo <= 4:
        stage = "спросил один раз"
    else:
        stage = "интересовался"
    if role == "клиент":
        if days is not None and days <= 30:
            act = "активный (≤30 дн.)"
        elif days is not None and days <= 120:
            act = "остывает (1–4 мес.)"
        else:
            act = "спящий (>4 мес.)"
    else:
        act = ""
    review = int(role in ("продавец/поставщик (проверить)", "нет данных") or (role == "клиент" and not top))
    rows.append(dict(tg_id=tg, имя=name or "", username=user or "", телефон=phone or "",
                     роль=role, стадия=stage, активность=act,
                     интересы=", ".join(top[:4]), последний_запрос=last_q,
                     рекомендация=int(referral), сообщений=mi + mo,
                     первое=(first or "")[:10], последнее=(last or "")[:10], проверить=review))

db.execute("drop table if exists profiles")
cols = list(rows[0].keys())
db.execute("create table profiles (" + ",".join(f'"{c}"' for c in cols) + ")")
db.executemany("insert into profiles values (" + ",".join("?" * len(cols)) + ")", [tuple(r.values()) for r in rows])
db.commit()
with open(H / "clients_segments.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
print(f"Профилей: {len(rows)} → {H/'clients_segments.csv'}")
