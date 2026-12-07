"""Админка и настройки уведомлений. Запуск: python -m tests.test_admin
БД проверяется всегда; API и бот-хендлеры, если установлены aiohttp и aiogram."""
import asyncio

from bot.db import Database


async def test_notif_and_ban():
    db = Database(":memory:")
    for i in (1, 2, 3):
        await db.upsert_user(i, f"U{i}", f"user{i}", "en")
    assert {u["id"] for u in await db.notify_users()} == {1, 2, 3}
    await db.set_notif(2, "results", False)
    assert {u["id"] for u in await db.notify_users("results")} == {1, 3}
    assert {u["id"] for u in await db.notify_users("remind")} == {1, 2, 3}
    await db.set_notify(3, False)
    assert {u["id"] for u in await db.notify_users()} == {1, 2}, "общий выключатель главнее"
    assert await db.set_banned(1, True) and (await db.get_user(1))["banned"] == 1
    assert {u["id"] for u in await db.notify_users()} == {2}, "заблокированным рассылка не идёт"
    try:
        await db.set_notif(2, "drop table users", True)
        raise AssertionError("неизвестный вид должен отклоняться")
    except KeyError:
        pass
    await db.set_favorite(2, "fav_driver", "norris")
    assert [f["id"] for f in await db.favorite_fans()] == [2]
    await db.set_notif(2, "fav", False)
    assert await db.favorite_fans() == []


async def test_admin_db():
    db = Database(":memory:")
    await db.upsert_user(10, "Ann", "ann", "ru")
    await db.upsert_user(11, "Bob", None, "uz")
    assert (await db.find_user("@ANN"))["id"] == 10 and (await db.find_user("11"))["id"] == 11
    assert await db.find_user("nobody") is None and await db.find_user("") is None
    c0 = (await db.get_user(10))["coins"]
    assert await db.grant_coins(10, 250) == c0 + 250
    assert await db.grant_coins(10, -10**9) == 0, "ниже нуля не уходим"
    assert await db.grant_coins(999, 5) is None
    await db.add_feedback(10, "please add dark mode", 3)
    await db.add_feedback(11, "second idea here", 3)
    s = await db.stats()
    assert s["users"] == 2 and s["feedback_new"] == 2 and s["langs"] == {"ru": 1, "uz": 1} and s["active_24h"] == 2, s
    fb = await db.list_feedback("new")
    assert fb[0]["name"] == "Bob" and fb[1]["username"] == "ann"
    assert await db.set_feedback_status(fb[0]["id"], "read") and len(await db.list_feedback("new")) == 1
    assert not await db.set_feedback_status(999, "read")
    await db.log_admin(1, "grant", 10, "250")
    assert (await db.recent_admin_log())[0]["action"] == "grant"


async def test_lists_and_broadcast():
    from bot.services import broadcast
    db = Database(":memory:")
    for i, coins in ((1, 50), (2, 900), (3, 10)):
        await db.upsert_user(i, f"U{i}", None, "en")
        await db.grant_coins(i, coins - (await db.get_user(i))["coins"])
    assert [u["id"] for u in await db.list_users("coins", 2)] == [2, 1]
    assert len(await db.list_users("new", 15)) == 3 and len(await db.list_users("active", 15)) == 3
    try:
        await db.list_users("coins; DROP TABLE users")
        raise AssertionError("сортировка только из белого списка")
    except KeyError:
        pass
    series = await db.signups_series(14)
    assert len(series) == 14 and series[-1]["n"] == 3 and sum(d["n"] for d in series) == 3
    await db.set_banned(3, True)
    got, notes = [], []

    async def send(uid, text):
        got.append(uid)
        return uid != 2

    async def report(note):
        notes.append(note)
    task = broadcast.start(send, db, 1, "hi", report, 0)
    await task
    assert got == [1, 2] and "доставлено 1, не доставлено 1" in notes[0]
    assert (await db.recent_admin_log(1))[0]["action"] == "broadcast"


async def test_migration():
    """Старая база без новых колонок обновляется при запуске и не теряет данные."""
    import os, sqlite3, tempfile
    path = os.path.join(tempfile.mkdtemp(), "old.sqlite3")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE users(id BIGINT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', username TEXT, lang TEXT NOT NULL DEFAULT 'en', tz TEXT, notify INTEGER NOT NULL DEFAULT 1, coins BIGINT NOT NULL DEFAULT 1000, last_daily TEXT, streak INTEGER NOT NULL DEFAULT 0, best_reaction INTEGER, fav_driver TEXT, fav_team TEXT, created_at TEXT NOT NULL)")
    con.execute("CREATE TABLE feedback(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id BIGINT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL)")
    con.execute("INSERT INTO users(id,name,coins,created_at) VALUES(5,'Old',777,'2026-01-01')")
    con.execute("INSERT INTO feedback(user_id,text,created_at) VALUES(5,'old idea','2026-01-02')")
    con.commit(); con.close()
    db = Database(path)
    u = await db.get_user(5)
    assert u["coins"] == 777 and u["n_remind"] == 1 and u["banned"] == 0
    assert (await db.list_feedback("new"))[0]["text"] == "old idea"
    await db.close()


async def test_api():
    try:
        from aiohttp.test_utils import TestClient, TestServer
        from bot import config
        from bot.web import server
        from tests.test_security import sign, TOKEN
    except ImportError:
        print("api: aiohttp не установлен, пропуск")
        return
    config.ADMIN_IDS = (100,)
    server.ADMIN_IDS = (100,)
    db = Database(":memory:")
    sent = []

    async def send_user(uid, text):
        sent.append((uid, text))
        return uid != 666
    client = TestClient(TestServer(server.create_app(TOKEN, db, object(), "bot", send_user=send_user)))
    await client.start_server()
    hdr = lambda uid: {"Authorization": "tma " + sign({"id": uid, "first_name": "X"})}
    try:
        for uid in (100, 200):
            assert (await client.get("/api/me", headers=hdr(uid))).status == 200
        assert (await (await client.get("/api/me", headers=hdr(100))).json())["is_admin"] is True
        assert (await (await client.get("/api/me", headers=hdr(200))).json())["is_admin"] is False
        # чужие не попадают в админку ни на одном маршруте
        for method, path in (("get", "/api/admin/stats"), ("get", "/api/admin/feedback"), ("get", "/api/admin/user?q=1"),
                             ("post", "/api/admin/grant"), ("post", "/api/admin/ban"), ("post", "/api/admin/feedback/1/read"), ("get", "/api/admin/users"), ("get", "/api/admin/log"),
                             ("post", "/api/admin/feedback/1/reply"), ("post", "/api/admin/broadcast")):
            r = await getattr(client, method)(path, headers=hdr(200), **({"json": {}} if method == "post" else {}))
            assert r.status == 403, (path, r.status)
            assert (await getattr(client, method)(path, **({"json": {}} if method == "post" else {}))).status == 401
        assert (await client.get("/api/admin/stats", headers=hdr(100))).status == 200
        # монеты и бан
        g = await client.post("/api/admin/grant", json={"user_id": 200, "amount": 500}, headers=hdr(100))
        assert g.status == 200 and (await g.json())["coins"] == 1500
        assert (await client.post("/api/admin/grant", json={"user_id": 200, "amount": 10**7}, headers=hdr(100))).status == 400
        assert (await client.post("/api/admin/grant", json={"user_id": 200, "amount": "5"}, headers=hdr(100))).status == 400
        assert (await client.post("/api/admin/ban", json={"user_id": 100, "banned": True}, headers=hdr(100))).status == 409
        assert (await client.post("/api/admin/ban", json={"user_id": 200, "banned": True}, headers=hdr(100))).status == 200
        assert (await client.get("/api/me", headers=hdr(200))).status == 403, "заблокированный не входит"
        assert (await client.post("/api/admin/ban", json={"user_id": 200, "banned": False}, headers=hdr(100))).status == 200
        assert (await client.get("/api/me", headers=hdr(200))).status == 200
        # новые вкладки
        st = await (await client.get("/api/admin/stats", headers=hdr(100))).json()
        assert len(st["signups"]) == 14
        us = await client.get("/api/admin/users?sort=coins", headers=hdr(100))
        assert us.status == 200 and len((await us.json())["items"]) == 2
        assert (await client.get("/api/admin/users?sort=evil", headers=hdr(100))).status == 400
        assert (await client.get("/api/admin/log", headers=hdr(100))).status == 200
        assert (await client.post("/api/admin/feedback/9999/reply", json={"text": "hi"}, headers=hdr(100))).status == 404
        assert (await client.post("/api/feedback", json={"text": "Добавьте карту трассы"}, headers=hdr(200))).status == 200
        fid = (await (await client.get("/api/admin/feedback", headers=hdr(100))).json())["items"][0]["id"]
        assert (await client.post(f"/api/admin/feedback/{fid}/reply", json={"text": ""}, headers=hdr(100))).status == 400
        assert (await client.post(f"/api/admin/feedback/{fid}/reply", json={"text": "<b>Спасибо</b>"}, headers=hdr(100))).status == 200
        assert sent[-1][0] == 200 and "&lt;b&gt;" in sent[-1][1], "ответ экранируется"
        # рассылка: предпросмотр, тест себе, подтверждение
        pv = await client.post("/api/admin/broadcast", json={"text": "Привет"}, headers=hdr(100))
        assert pv.status == 200 and (await pv.json())["recipients"] == 2 and len(sent) == 1
        ts = await client.post("/api/admin/broadcast", json={"text": "Привет", "test": True}, headers=hdr(100))
        assert (await ts.json())["sent"] is True and sent[-1][0] == 100
        assert (await client.post("/api/admin/broadcast", json={"text": "x" * 4000}, headers=hdr(100))).status == 400
        assert (await client.post("/api/admin/broadcast", json={"text": "Привет", "confirm": "yes"}, headers=hdr(100))).status == 200
        from bot.services import broadcast
        await broadcast.wait_all()
        # настройки уведомлений
        assert (await client.post("/api/settings", json={"notif": {"results": False}}, headers=hdr(200))).status == 200
        assert (await (await client.get("/api/me", headers=hdr(200))).json())["notif"]["results"] is False
        assert (await client.post("/api/settings", json={"notif": {"evil": True}}, headers=hdr(200))).status == 400
        assert (await client.post("/api/settings", json={"notif": {"fav": "yes"}}, headers=hdr(200))).status == 400
    finally:
        await client.close()


async def test_bot_commands():
    try:
        from bot.handlers import admin
    except ImportError:
        print("bot: aiogram не установлен, пропуск")
        return
    assert not admin.is_admin(5)


def main():
    asyncio.run(test_notif_and_ban()); print("notif and ban ok")
    asyncio.run(test_admin_db()); print("admin db ok")
    asyncio.run(test_lists_and_broadcast()); print("lists and broadcast ok")
    asyncio.run(test_migration()); print("migration ok")
    asyncio.run(test_api()); print("api ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
