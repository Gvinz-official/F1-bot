"""Запуск: python -m tests.test_backend  (нужны aiohttp, httpx, python-dotenv)."""
import asyncio
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from aiohttp.test_utils import TestClient, TestServer

from bot.db import Database
from bot.services import game
from bot.services.notifier import Notifier
from bot.utils.dates import parse_dt
from bot.web import server
from bot.web.auth import validate_init_data

TOKEN = "123456:TEST"
NOW = datetime.now(timezone.utc)


def iso_parts(dt):
    return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S") + "Z"


def sess(dt):
    d, t = iso_parts(dt)
    return {"date": d, "time": t}


def make_race(rnd, race_dt):
    d, t = iso_parts(race_dt)
    return {
        "season": "2026", "round": str(rnd), "raceName": f"Test GP {rnd}",
        "Circuit": {"circuitName": "Circuit", "Location": {"locality": "Town", "country": "Land"}},
        "date": d, "time": t,
        "FirstPractice": sess(race_dt - timedelta(days=2)),
        "Qualifying": sess(race_dt - timedelta(days=1)),
    }


def drv(i):
    return {"driverId": f"d{i}", "code": f"D{i}", "permanentNumber": str(i),
            "givenName": "Name", "familyName": f"Fam{i}", "nationality": "X"}


def standing(i):
    return {"position": str(i), "points": str(100 - i * 10), "wins": str(max(3 - i, 0)),
            "Driver": drv(i),
            "Constructors": [{"constructorId": f"t{(i + 1) // 2}", "name": f"Team{(i + 1) // 2}"}]}


def result(i, pos, grid=None):
    return {"position": str(pos), "grid": str(grid or pos), "points": "0", "status": "Finished",
            "Time": {"time": "1:30:00"}, "Driver": drv(i),
            "Constructor": {"constructorId": f"t{(i + 1) // 2}", "name": f"Team{(i + 1) // 2}"}}


def qrow(i, pos, q1="", q2="", q3=""):
    return {"position": str(pos), "number": str(i), "Driver": drv(i),
            "Constructor": {"constructorId": f"t{(i + 1) // 2}", "name": f"Team{(i + 1) // 2}"},
            "Q1": q1, "Q2": q2, "Q3": q3}


QUALI = [qrow(1, 1, "1:22.1", "1:21.8", "1:21.695"), qrow(2, 2, "1:22.2", "1:21.9", "1:21.823"),
         qrow(3, 3, "1:22.3", "1:22.0", "1:22.175"), qrow(4, 4, "1:22.4", "1:22.1", "1:22.245"),
         qrow(5, 5, "1:22.9", "1:22.5", ""), qrow(6, 6, "1:23.4", "", "")]


class FakeF1:
    def __init__(self):
        self.past = make_race(1, NOW - timedelta(days=7))
        self.future = make_race(2, NOW + timedelta(days=7))
        self.quali = {"2026:1": dict(self.past, QualifyingResults=QUALI)}

    async def get_schedule(self): return [self.past, self.future]
    async def get_next_race(self): return self.future
    async def get_standings(self): return [standing(i) for i in range(1, 7)]
    async def get_season_drivers(self): return []
    async def get_constructor_standings(self):
        return [{"position": str(i), "points": "50", "wins": "1",
                 "Constructor": {"constructorId": f"t{i}", "name": f"Team{i}", "nationality": "X"}}
                for i in (1, 2, 3)]
    async def get_last_results(self):
        r = dict(self.past)
        r["Results"] = [result(1, 1), result(2, 2), result(3, 3), result(4, 4)]
        return r
    async def get_race_results(self, season, rnd):
        # d2 победил, d1 второй, d4 третий, d3 — не финишировал в зачёте дуэли (нет в списке)
        r = dict(self.past)
        r["Results"] = [result(2, 1, grid=3), result(1, 2, grid=2), result(4, 3, grid=1)]
        return r if str(rnd) == "1" else None
    async def get_qualifying(self, season, rnd):
        return [{"position": "1", "Driver": drv(4)}]
    async def get_qualifying_race(self, season, rnd):
        return self.quali.get(f"{season}:{rnd}")
    async def get_latest_qualifying(self):
        return self.quali.get("2026:2") or self.quali.get("2026:1")
    async def get_practice_rows(self, season, rnd, key):
        return getattr(self, "practice", {}).get(f"{season}:{rnd}:{key}")
    async def get_sprint_results(self, season, rnd):
        return None
    async def get_driver_season_stats(self, driver_id):
        return {"podiums": 3, "poles": 1}
    async def get_driver_career(self, driver_id):
        return {"seasons": 3, "titles": 1, "wins": 5, "points": 300, "best": 1, "first": "2024", "history": []}
    async def get_constructor_career(self, cid):
        return {"seasons": 10, "titles": 2, "wins": 9, "points": 900, "best": 1, "first": "2016", "history": []}


def init_data(user_id, name="Tester", token=TOKEN, age=0):
    fields = {"auth_date": str(int(time.time()) - age), "query_id": "AAA",
              "user": json.dumps({"id": user_id, "first_name": name, "language_code": "ru"})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def hdr(user_id, **kw):
    return {"Authorization": "tma " + init_data(user_id, **kw)}


async def main():
    # --- auth ---
    assert validate_init_data(init_data(7), TOKEN)["id"] == 7
    assert validate_init_data(init_data(7), "other:token") is None
    assert validate_init_data(init_data(7).replace("Tester", "Hacker"), TOKEN) is None
    assert validate_init_data(init_data(7, age=3 * 86400), TOKEN) is None
    print("auth ok")

    db = Database(":memory:")
    f1 = FakeF1()
    app = server.create_app(TOKEN, db, f1, "f1testbot")
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        assert (await client.get("/api/me")).status == 401
        assert (await client.get("/healthz")).status == 200
        r = await client.get("/")
        assert r.status == 200 and "no-cache" in r.headers["Cache-Control"]

        # --- профиль ---
        me = await (await client.get("/api/me", headers=hdr(1))).json()
        assert me["coins"] == 1000 and me["lang"] == "ru" and me["daily_available"]
        assert me["invite_link"] == "https://t.me/f1testbot?start=ref_1"
        r = await client.post("/api/settings", json={"lang": "en", "notify": False, "tz": "Asia/Tashkent"}, headers=hdr(1))
        assert r.status == 200
        me = await (await client.get("/api/me", headers=hdr(1))).json()
        assert me["lang"] == "en" and me["notify"] is False and me["tz"] == "Asia/Tashkent"
        assert (await client.post("/api/settings", json={"tz": "Mars/Base"}, headers=hdr(1))).status == 400
        assert (await client.post("/api/settings", json={"lang": "de"}, headers=hdr(1))).status == 400
        d1 = await (await client.post("/api/daily", headers=hdr(1))).json()
        assert d1["bonus"] == 200 and d1["streak"] == 1 and d1["coins"] == 1200
        assert (await client.post("/api/daily", headers=hdr(1))).status == 409
        # любимые пилот и команда
        assert (await client.post("/api/settings", json={"fav_driver": "d3", "fav_team": "t2"}, headers=hdr(1))).status == 200
        me = await (await client.get("/api/me", headers=hdr(1))).json()
        assert me["fav_driver"] == "d3" and me["fav_team"] == "t2"
        fav = await (await client.get("/api/favorite", headers=hdr(1))).json()
        assert fav["driver"]["id"] == "d3" and fav["driver"]["podiums"] == 3 and fav["driver"]["poles"] == 1
        assert fav["driver"]["last"]["pos"] == 3 and fav["team"]["id"] == "t2" and fav["team"]["points"] == 50
        assert (await client.post("/api/settings", json={"fav_driver": "BAD ID!"}, headers=hdr(1))).status == 400
        assert (await client.post("/api/settings", json={"fav_team": 5}, headers=hdr(1))).status == 400
        await client.post("/api/settings", json={"fav_driver": ""}, headers=hdr(1))
        fav = await (await client.get("/api/favorite", headers=hdr(1))).json()
        assert fav["driver"] is None and fav["team"]["id"] == "t2"
        await client.post("/api/settings", json={"fav_team": None}, headers=hdr(1))
        print("profile ok")

        # --- данные ---
        cal = await (await client.get("/api/calendar", headers=hdr(1))).json()
        assert len(cal["races"]) == 2 and cal["next_round"] == 2
        assert cal["races"][0]["done"] and not cal["races"][1]["done"]
        assert [s["key"] for s in cal["races"][1]["sessions"]] == ["fp1", "quali", "race"]
        last = await (await client.get("/api/last", headers=hdr(1))).json()
        assert last["rows"][0]["code"] == "D1"
        st = await (await client.get("/api/standings/drivers", headers=hdr(1))).json()
        assert st["rows"][0]["team_id"] == "t1" and st["rows"][0]["points"] == 90
        tm = await (await client.get("/api/team/t1", headers=hdr(1))).json()
        assert len(tm["drivers"]) == 2 and tm["career"]["titles"] == 2
        dr = await (await client.get("/api/driver/d3", headers=hdr(1))).json()
        assert dr["current"]["name"] == "Name Fam3" and dr["career"]["wins"] == 5
        assert (await client.get("/api/driver/BAD!ID", headers=hdr(1))).status in (400, 404)
        qa = await (await client.get("/api/qualifying", headers=hdr(1))).json()
        assert [r["text"] for r in qa["rows"][:3]] == ["1:21.695", "+0.128", "+0.480"], qa["rows"][:3]
        assert qa["rows"][4]["text"] == "1:22.5" and qa["rows"][5]["text"] == "1:23.4"
        assert qa["summary"] == {"pole": "Fam1", "p2": "Fam2", "gap": 0.128} and qa["weekend"] is False
        assert qa["race"]["round"] == 1
        # резервные и тестовые пилоты из списка «пилотов сезона» в зачёт попадать не должны
        async def reserve_drivers(): return [drv(1), drv(9), drv(10)]
        f1.get_season_drivers = reserve_drivers
        st = await (await client.get("/api/standings/drivers", headers=hdr(1))).json()
        assert [r["id"] for r in st["rows"]] == [f"d{i}" for i in range(1, 7)], st["rows"]
        f1.get_season_drivers = FakeF1.get_season_drivers.__get__(f1)
        print("data ok")

        # --- рынки и ставки ---
        mk = await (await client.get("/api/markets", headers=hdr(1))).json()
        assert mk["open"] and len(mk["markets"]["winner"]) == 6 and len(mk["markets"]["h2h"]) == 3
        odds = {e["id"]: e["odds"] for e in mk["markets"]["winner"]}
        assert odds["d1"] < odds["d6"], "лидер должен иметь меньший коэффициент"
        assert all(1.1 <= o <= 99 for o in odds.values())
        pod = {e["id"]: e["odds"] for e in mk["markets"]["podium"]}
        assert all(pod[k] < odds[k] for k in odds), "подиум должен быть дешевле победы"

        async def bet(uid, **body):
            return await client.post("/api/bets", json=body, headers=hdr(uid))

        r = await bet(1, kind="winner", pick="d1", stake=500)
        assert r.status == 200, await r.text()
        assert (await r.json())["coins"] == 700
        assert (await bet(1, kind="winner", pick="d2", stake=100)).status == 409  # дубль
        assert (await bet(1, kind="winner", pick="zzz", stake=100)).status == 400
        assert (await bet(1, kind="winner", pick="d1", stake=5)).status == 400
        assert (await bet(1, kind="winner", pick="d1", stake=9999)).status == 400
        assert (await bet(1, kind="winner", pick="d1", stake="100")).status == 400
        assert (await bet(1, kind="winner", pick="d1", stake=True)).status == 400
        assert (await bet(1, kind="podium", pick="d2", stake=500)).status == 200
        r = await bet(1, kind="pole", pick="d4", stake=500)
        assert r.status == 409 and (await r.json())["error"] == "no_funds"
        h = await bet(1, kind="h2h", pick="d1", ref="t1", stake=100)
        assert h.status == 200
        assert (await bet(1, kind="h2h", pick="d5", ref="t1", stake=100)).status == 400
        mk = await (await client.get("/api/markets", headers=hdr(1))).json()
        assert len(mk["my_bets"]) == 3 and mk["coins"] == 100
        print("bets ok")

        # --- расчёт ---
        # ставки пользователя 1 переносим на раунд 1 (прошедший), где известны результаты
        db._store._db.conn.execute("UPDATE bets SET round=1")
        db._store._db.conn.commit()
        await db.get_user(1)
        await db.upsert_user(2, "Second", None, "en")
        await db.place_bet(2, "2026", 1, "Test GP 1", "pole", "d4", "", "", 100, 5.0)
        await db.place_bet(2, "2026", 1, "Test GP 1", "h2h", "d3", "t2", "d4", 100, 2.0)  # d3 нет в результатах -> void
        settled = await game.settle_pending(db, f1)
        by = {(b["user_id"], b["kind"]): b for b in settled}
        assert by[(1, "winner")]["status"] == "lost"      # победил d2
        assert by[(1, "podium")]["status"] == "won"       # d2 на подиуме
        assert by[(1, "h2h")]["status"] == "lost"         # d2 финишировал выше d1
        assert by[(2, "pole")]["status"] == "won"         # поул у d4
        assert by[(2, "h2h")]["status"] == "void"         # d3 нет в результатах -> возврат
        assert await game.settle_pending(db, f1) == [], "повторный расчёт ничего не меняет"
        u1, u2 = await db.get_user(1), await db.get_user(2)
        podium_odds = next(b for b in settled if b["user_id"] == 1 and b["kind"] == "podium")["payout"]
        assert u1["coins"] == 100 + podium_odds
        assert u2["coins"] == 1000 - 200 + 500 + 100      # pole x5.0 и возврат дуэли
        print("settle ok")

        # --- игра на реакцию ---
        r = await client.post("/api/reaction/start", headers=hdr(1))
        st = await r.json()
        assert 900 <= st["delay_ms"] <= 2800 and st["lights_ms"] == 3000
        # слишком быстрый ответ (клиент «соврал») отклоняется
        r = await client.post("/api/reaction/finish", json={"token": st["token"], "reaction_ms": 150}, headers=hdr(1))
        assert r.status == 400
        st = await (await client.post("/api/reaction/start", headers=hdr(1))).json()
        tok = app[server.REACTION_TOKENS]
        uid, started, delay = tok[st["token"]]
        tok[st["token"]] = (uid, started - 10, delay)       # «прошло» 10 секунд
        r = await client.post("/api/reaction/finish", json={"token": st["token"], "reaction_ms": 230}, headers=hdr(1))
        fin = await r.json()
        assert r.status == 200 and fin["rewarded"] and fin["reward"] == 30 and fin["best"] == 230
        # токен одноразовый
        r = await client.post("/api/reaction/finish", json={"token": st["token"], "reaction_ms": 230}, headers=hdr(1))
        assert r.status == 400
        # чужой токен
        st = await (await client.post("/api/reaction/start", headers=hdr(1))).json()
        r = await client.post("/api/reaction/finish", json={"token": st["token"], "reaction_ms": 300}, headers=hdr(2))
        assert r.status == 400
        # дневной лимит наград
        for _ in range(10):
            st = await (await client.post("/api/reaction/start", headers=hdr(2))).json()
            uid, started, delay = tok[st["token"]]
            tok[st["token"]] = (uid, started - 10, delay)
            fin = await (await client.post("/api/reaction/finish", json={"token": st["token"], "reaction_ms": 280}, headers=hdr(2))).json()
        assert fin["rewarded"] is False and fin["plays_left"] == 0
        print("reaction ok")

        # --- друзья и рейтинг ---
        assert await db.add_friends(1, 2) is True and await db.add_friends(2, 1) is False
        lb = await (await client.get("/api/leaderboard?scope=global&board=coins", headers=hdr(1))).json()
        assert [r["rank"] for r in lb["rows"]] == [1, 2] and sum(r["me"] for r in lb["rows"]) == 1
        fr = await (await client.get("/api/leaderboard?scope=friends&board=reaction", headers=hdr(1))).json()
        assert fr["rows"][0]["value"] == 230 and fr["me_rank"] == 1
        await db.upsert_user(3, "Loner", None, "en")
        lone = await (await client.get("/api/leaderboard?scope=friends&board=coins", headers=hdr(3))).json()
        assert len(lone["rows"]) == 1 and lone["rows"][0]["me"]
        assert (await client.get("/api/leaderboard?scope=x", headers=hdr(1))).status == 400
        hist = await (await client.get("/api/bets/history", headers=hdr(1))).json()
        assert len(hist["bets"]) == 3 and hist["bets"][0]["pick_name"].startswith("Name")
        print("social ok")

        # --- закрытие ставок после старта квалификации ---
        f1.future = make_race(2, NOW + timedelta(hours=5))
        f1.future["Qualifying"] = sess(NOW - timedelta(minutes=5))
        r = await bet(3, kind="winner", pick="d1", stake=50)
        assert r.status == 409 and (await r.json())["error"] == "closed"
        mk = await (await client.get("/api/markets", headers=hdr(3))).json()
        assert mk["open"] is False
        print("closing ok")
    finally:
        await client.close()

    # --- уведомления ---
    sent = []

    photos = {}

    async def send(uid, text, lang, photo=None, caption=None):
        sent.append((uid, lang, text))
        if photo:
            photos[uid] = (photo, caption)

    db2 = Database(":memory:")
    await db2.upsert_user(10, "Ru", None, "ru")
    await db2.upsert_user(11, "En", None, "en")
    await db2.upsert_user(12, "Muted", None, "en")
    await db2.set_notify(12, False)
    f1b = FakeF1()
    race_dt = NOW + timedelta(hours=26)
    f1b.future = make_race(2, race_dt)
    f1b.future["Qualifying"] = sess(NOW + timedelta(minutes=30))
    f1b.past = make_race(1, NOW - timedelta(hours=5))
    n = Notifier(db2, f1b, send, settle_interval=0)
    await n.tick(NOW)
    texts = {(uid, text) for uid, _, text in sent}
    assert {uid for uid, _ in texts} == {10, 11}, "выключенные уведомления не получают сообщений"
    assert any("Квалификация" in text and "через час" in text for uid, text in texts if uid == 10)
    assert any("Qualifying" in text and "in 1 hour" in text for uid, text in texts if uid == 11)
    assert any("<b>Race</b>" in text and "Winner:" in text for uid, text in texts if uid == 11), "итоги свежей гонки"
    count = len(sent)
    await n.tick(NOW + timedelta(seconds=30))
    assert len(sent) == count, "повторов быть не должно"
    await n.tick(f1b.future and parse_dt(f1b.future["Qualifying"]) + timedelta(minutes=1))
    assert any("стартует" in t for _, _, t in sent) and any("starting now" in t for _, _, t in sent)
    # ставка пользователя 10 на прошедшую гонку закрывается и приходит сообщение
    await db2.place_bet(10, "2026", 1, "Test GP 1", "winner", "d2", "", "", 100, 3.0)
    f1b.past = make_race(1, NOW - timedelta(hours=5))
    before = len(sent)
    await n.tick(NOW + timedelta(minutes=45))
    assert len(sent) == before + 1 and "+300" in sent[-1][2], sent[-1]
    # итоги квалификации: после старта квалы + 30 минут, один раз, только подписчикам
    from bot.services import quali as qsvc
    notimes = [qrow(i, i) for i in range(1, 5)]
    assert not qsvc.has_times(notimes) and qsvc.has_times(QUALI)
    txt = qsvc.build_text("ru", "Test GP", notimes)
    assert "—" not in txt and "·" not in txt.split("Итоговый протокол")[1].split("⏳")[0] and "⏳" in txt, txt
    f1b.quali["2026:2"] = dict(f1b.future, QualifyingResults=notimes)
    before = len(sent)
    q_dt = parse_dt(f1b.future["Qualifying"])
    await n.tick(q_dt + timedelta(minutes=65))  # квалификация закончилась, но времён в источнике ещё нет
    assert len(sent) == before, "без времён рассылки быть не должно"
    f1b.quali["2026:2"] = dict(f1b.future, QualifyingResults=QUALI)
    await n.tick(q_dt + timedelta(minutes=70))
    new = sent[before:]
    assert {u for u, _, _ in new} == {10, 11}, new
    ru = next(x for u, _, x in new if u == 10)
    en = next(x for u, _, x in new if u == 11)
    assert "<b>Квалификация</b> — Test GP 2" in ru and "Поул:" in ru and "1:21.695" in ru and "(+0.128)" in ru
    assert "<b>Qualifying</b> — Test GP 2" in en and "Pole:" in en and "(+0.480)" in en
    await n.tick(q_dt + timedelta(minutes=90))
    assert len(sent) == before + 2, "повторной рассылки быть не должно"
    print("notifier ok")

    # --- совмещение Jolpica + OpenF1 (запасные времена квалификации) ---
    import httpx
    from bot.services.f1_client import F1Client
    from bot.services.openf1 import OpenF1Client

    q_dt = NOW - timedelta(hours=10)
    calls = []

    def of1_handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/sessions"):
            return httpx.Response(200, json=[
                {"session_key": 99, "date_start": "2026-03-07T04:00:00+00:00"},
                {"session_key": 111, "date_start": q_dt.isoformat()}])
        assert request.url.params["session_key"] == "111"
        return httpx.Response(200, json=[
            {"driver_number": 1, "position": 1, "duration": [82.1, 81.8, 81.695]},
            {"driver_number": 2, "position": 2, "duration": [82.2, 81.9, 81.823]},
            {"driver_number": 4, "position": 4, "duration": [83.4, None, None]},
            {"driver_number": 3, "position": 3, "duration": 90.0}])  # неожиданный формат пропускаем

    of = OpenF1Client(transport=httpx.MockTransport(of1_handler))
    times = await of.qualifying_times(2026, q_dt)
    assert times == {1: [82.1, 81.8, 81.695], 2: [82.2, 81.9, 81.823], 4: [83.4, None, None]}, times
    assert await of.qualifying_times(2026, q_dt + timedelta(days=3)) is None, "чужая сессия не подходит"
    assert calls.count("/v1/sessions") == 1, "список сессий кешируется"
    assert qsvc.fmt_seconds(81.695) == "1:21.695" and qsvc.fmt_seconds(59.9996) == "1:00.000"

    # итоги Jolpica без времён + времена из OpenF1 -> протокол как обычно
    filled = qsvc.fill_times([qrow(i, i) for i in range(1, 5)], times)
    rows = qsvc.build_rows(filled)
    assert [r["text"] for r in rows] == ["1:21.695", "+0.128", "", "1:23.400"], rows
    assert qsvc.summary(filled)["gap"] == 0.128

    # весь путь через F1Client: Jolpica отдал порядок без времён
    sched_race = make_race(7, q_dt + timedelta(days=1))
    sched_race["Qualifying"] = sess(q_dt)
    plain = dict(sched_race, QualifyingResults=[qrow(i, i) for i in range(1, 5)])
    sched_race8 = dict(sched_race, round="8")  # отдельный этап: кеш клиента общий между экземплярами

    async def fake_get(path):
        if path.startswith("/current.json"):
            return {"RaceTable": {"Races": [sched_race, sched_race8]}}
        return {"RaceTable": {"Races": [plain]}}

    of2 = OpenF1Client(transport=httpx.MockTransport(of1_handler))
    client2 = F1Client(openf1=of2)
    client2._get = fake_get
    merged = await client2.get_qualifying_race("2026", "7")
    assert qsvc.has_times(merged["QualifyingResults"]) and merged["QualifyingResults"][0]["Q3"] == "1:21.695"

    # OpenF1 лёг: бот остаётся на данных Jolpica, без исключений
    def broken(request): return httpx.Response(503)
    client3 = F1Client(openf1=OpenF1Client(transport=httpx.MockTransport(broken)))
    client3._get = fake_get
    kept = await client3.get_qualifying_race("2026", "8")
    assert not qsvc.has_times(kept["QualifyingResults"]) and len(kept["QualifyingResults"]) == 4
    for c in (of, of2, client2, client3):
        await c.close()
    print("openf1 ok")

    # карточка-картинка: все 22 пилота, длинные фамилии, без времён, английский язык
    import io
    from PIL import Image
    from bot.services import card
    big = []
    for i in range(1, 23):
        q3 = f"1:21.{600 + i * 40}" if i <= 10 else ""
        q2 = f"1:22.{100 + i * 20}" if 10 < i <= 16 else ""
        q1 = f"1:23.{200 + i * 30}" if i > 16 else ""
        big.append(qrow(i, i, q1, q2, q3))
    big[4]["Driver"] = dict(drv(5), familyName="Hülkenberg-Montoya-Wolfschmidt")
    png = card.render_quali_card("ru", "Qatar Grand Prix", big)
    im = Image.open(io.BytesIO(png))
    assert im.size[0] == 800 and 1000 < im.size[1] <= 1400, im.size
    assert Image.open(io.BytesIO(card.render_quali_card("en", "Test GP", notimes))).size[0] == 800
    assert card.render_safe("ru", "x", [{"position": "1"}]) is None, "сбой рисования не должен падать"
    open("/tmp/card_test.png", "wb").write(png)
    print("card ok")

    # миграция: база первой версии без колонок любимых пилота и команды
    import os, sqlite3, tempfile
    path = os.path.join(tempfile.mkdtemp(), "old.sqlite3")
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '', username TEXT, lang TEXT NOT NULL DEFAULT 'en', "
                "tz TEXT, notify INTEGER NOT NULL DEFAULT 1, coins INTEGER NOT NULL DEFAULT 1000, last_daily TEXT, "
                "streak INTEGER NOT NULL DEFAULT 0, best_reaction INTEGER, created_at TEXT NOT NULL)")
    old.execute("INSERT INTO users(id,name,created_at) VALUES(7,'Old','2026-01-01T00:00:00Z')")
    old.commit(); old.close()
    migrated = Database(path)
    assert (await migrated.get_user(7))["fav_driver"] is None
    await migrated.set_favorite(7, "fav_driver", "norris")
    assert (await migrated.get_user(7))["fav_driver"] == "norris"
    try:
        await migrated.set_favorite(7, "coins", "1")
        raise AssertionError("произвольные поля менять нельзя")
    except ValueError:
        pass
    Database(path)  # повторное открытие не падает на уже добавленных колонках
    print("migration ok")

    # итоги карьеры пилота: подиумы = победы + вторые + третьи места, поулы отдельно
    totals_client = F1Client(openf1=OpenF1Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))

    async def fake_totals_get(path):
        return {"total": {"/results/1": "5", "/results/2": "3", "/results/3": "2", "/qualifying/1": "4"}[
            next(k for k in ("/results/1", "/results/2", "/results/3", "/qualifying/1") if k in path)]}

    totals_client._get = fake_totals_get
    assert await totals_client.get_driver_totals("totals_driver") == {"podiums": 10, "poles": 4}

    async def broken_get(path):
        raise httpx.ConnectError("нет сети")

    totals_client._get = broken_get
    assert await totals_client.get_driver_totals("other_driver") == {"podiums": None, "poles": None}
    await totals_client.close()
    print("totals ok")
    print("ALL OK")


if __name__ == "__main__":
    asyncio.run(main())
