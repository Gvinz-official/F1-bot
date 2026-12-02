"""Лиги, достижения, карточки для друзей. Запуск: python -m tests.test_social
Часть про БД, достижения и картинки работает без aiohttp; API проверяется, если aiohttp установлен."""
import asyncio

from bot.config import MAX_LEAGUE_MEMBERS, MAX_LEAGUES_PER_USER
from bot.db import Database
from bot.services import achievements, sharecard

PNG = b"\x89PNG\r\n\x1a\n"


async def test_leagues_db():
    db = Database(":memory:")
    for i in (1, 2, 3):
        await db.upsert_user(i, f"U{i}", None, "en")
    st, lg = await db.create_league(1, "  My   crew  ")
    assert st == "ok" and lg["name"] == "My crew" and lg["members"] == 1 and lg["is_owner"] and len(lg["code"]) == 6
    assert (await db.create_league(1, "   "))[0] == "bad_name"
    st, joined = await db.join_league(2, lg["code"].lower())
    assert st == "ok" and joined["members"] == 2 and not joined["is_owner"]
    assert (await db.join_league(2, lg["code"]))[0] == "already"
    assert (await db.join_league(3, "NOPE00"))[0] == "not_found" and (await db.join_league(3, ""))[0] == "not_found"
    assert await db.get_league(lg["id"], 3) is None and (await db.get_league(lg["id"], 2))["name"] == "My crew"
    # таблица лиги: только участники
    await db.add_coins(2, 500)
    rows = await db.leaderboard("coins", await db.league_member_ids(lg["id"]), 50)
    assert [r["id"] for r in rows] == [2, 1], rows
    # владелец уходит: роль переходит, последний уходит: лига удаляется
    assert await db.leave_league(1, lg["id"]) and (await db.get_league(lg["id"], 2))["is_owner"]
    assert not await db.leave_league(1, lg["id"])
    assert await db.leave_league(2, lg["id"]) and (await db.join_league(3, lg["code"]))[0] == "not_found"
    # лимиты
    for i in range(MAX_LEAGUES_PER_USER):
        assert (await db.create_league(1, f"L{i}"))[0] == "ok"
    assert (await db.create_league(1, "extra"))[0] == "limit"
    _, big = await db.create_league(3, "Big")
    for uid in range(100, 100 + MAX_LEAGUE_MEMBERS - 1):
        await db.upsert_user(uid, f"B{uid}", None, "en")
        assert (await db.join_league(uid, big["code"]))[0] == "ok"
    await db.upsert_user(999, "Late", None, "en")
    assert (await db.join_league(999, big["code"]))[0] == "full"
    # пользователь, уже состоящий в максимуме лиг, не может вступить ещё
    _, free = await db.create_league(3, "Free")
    assert len(await db.user_leagues(1)) == MAX_LEAGUES_PER_USER and (await db.join_league(1, free["code"]))[0] == "limit"


async def test_achievements():
    db = Database(":memory:")
    await db.upsert_user(1, "A", None, "en")
    items, fresh = await achievements.refresh(db, 1)
    assert fresh == [] and len(items) == len(achievements.ACHIEVEMENTS) and not any(i["earned"] for i in items)
    await db.record_reaction(1, 240, 5, 8)
    await db.create_league(1, "L")
    await db.add_coins(1, 5000)
    items, fresh = await achievements.refresh(db, 1)
    assert set(fresh) == {"react_300", "react_250", "league_join", "coins_5000"}, fresh
    assert (await achievements.refresh(db, 1))[1] == [], "повторно не выдаётся"
    assert {i["key"] for i in items if i["earned"]} == set(fresh)
    # более быстрая реакция открывает следующий уровень, потерянное не отбирается
    await db.record_reaction(1, 190, 5, 8)
    assert (await achievements.refresh(db, 1))[1] == ["react_200"]
    # ставки: выигрыш и проигрыш
    await db.place_bet(1, 2026, 1, "GP", "winner", "d1", "", "", 50, 2.0)
    await db.place_bet(1, 2026, 1, "GP", "pole", "d2", "", "", 50, 2.0)
    await db.settle_bet(1, "won", 100)
    await db.settle_bet(2, "lost", 0)
    stats = await db.achievement_stats(1)
    assert stats["bets"] == 2 and stats["wins"] == 1
    assert set((await achievements.refresh(db, 1))[1]) == {"first_bet", "first_win"}
    assert (await db.get_bet(1, 1))["pick"] == "d1" and await db.get_bet(2, 1) is None
    assert await db.achievement_stats(404) is None and await achievements.refresh(db, 404) == ([], [])


def test_sharecards():
    data = {
        "reaction": {"name": "Gvinz", "ms": 243, "best": 221, "streak": 4},
        "bet": {"name": "Gvinz", "race": "Qatar Grand Prix", "kind": "h2h", "pick_name": "Max Verstappen",
                "opponent_name": "Isack Hadjar", "odds": 1.85, "stake": 250},
        "profile": {"name": "Gvinz", "coins": 12450, "streak": 5, "best": None, "friends": 3, "ach": 6, "ach_total": 13},
    }
    for lang in ("en", "ru", "uz", "zz"):
        for kind, d in data.items():
            assert sharecard.render_share_card(lang, kind, d)[:8] == PNG, (lang, kind)
    long_name = dict(data["bet"], pick_name="Very Long Driver Name Number Two Of Three Hundred", name="N" * 80)
    assert sharecard.render_safe("ru", "bet", long_name)[:8] == PNG
    assert sharecard.render_safe("en", "nonsense", {}) is None, "ошибка рисования не должна падать наружу"
    cap = sharecard.caption("ru", "bet", data["bet"], "https://t.me/x?start=ref_1")
    assert "Гран-при Катара" in cap and cap.endswith("https://t.me/x?start=ref_1")
    assert "243" in sharecard.caption("en", "reaction", data["reaction"])


async def test_api():
    try:
        from aiohttp.test_utils import TestClient, TestServer
    except ImportError:
        print("api: aiohttp не установлен, пропуск")
        return
    from bot.web import server
    from tests.test_backend import FakeF1, TOKEN, hdr

    db = Database(":memory:")
    sent = []

    async def send(uid, text, lang, photo=None, caption=None):
        sent.append((uid, text, lang, photo))

    client = TestClient(TestServer(server.create_app(TOKEN, db, FakeF1(), "f1testbot", send_photo=send)))
    await client.start_server()
    try:
        assert (await client.get("/api/leagues")).status == 401
        r = await client.post("/api/leagues", json={"name": "Crew"}, headers=hdr(1))
        lg = await r.json()
        assert r.status == 201 and lg["owner"] and lg["invite_link"] == f"https://t.me/f1testbot?start=lg_{lg['code']}"
        assert (await client.post("/api/leagues", json={"name": "  "}, headers=hdr(1))).status == 400
        assert (await client.post("/api/leagues", json={"name": 5}, headers=hdr(1))).status == 400
        r = await client.post("/api/leagues/join", json={"code": lg["code"]}, headers=hdr(2))
        assert r.status == 200 and (await r.json())["status"] == "ok"
        assert (await client.post("/api/leagues/join", json={"code": "NOPE00"}, headers=hdr(2))).status == 404
        assert (await client.post("/api/leagues/join", json={}, headers=hdr(2))).status == 404
        page = await (await client.get(f"/api/leagues/{lg['id']}?board=coins", headers=hdr(2))).json()
        assert page["members"] == 2 and len(page["rows"]) == 2 and sum(1 for x in page["rows"] if x["me"]) == 1
        assert (await client.get(f"/api/leagues/{lg['id']}", headers=hdr(3))).status == 404, "чужая лига закрыта"
        assert (await client.get(f"/api/leagues/{lg['id']}?board=x", headers=hdr(2))).status == 400
        assert len((await (await client.get("/api/leagues", headers=hdr(2))).json())["leagues"]) == 1
        assert (await client.post(f"/api/leagues/{lg['id']}/leave", headers=hdr(3))).status == 404

        ach = await (await client.get("/api/achievements", headers=hdr(1))).json()
        assert len(ach["items"]) == len(achievements.ACHIEVEMENTS) and "league_join" in ach["new"]
        assert (await (await client.get("/api/achievements", headers=hdr(1))).json())["new"] == []

        # карточки
        assert (await client.post("/api/share", json={"kind": "x"}, headers=hdr(1))).status == 400
        assert (await client.post("/api/share", json={"kind": "reaction"}, headers=hdr(1))).status == 409
        assert (await client.post("/api/share", json={"kind": "bet", "bet_id": 99}, headers=hdr(1))).status == 404
        assert (await client.post("/api/share", json={"kind": "profile"}, headers=hdr(1))).status == 200
        assert len(sent) == 1 and sent[0][0] == 1 and sent[0][3][:8] == PNG and "start=ref_1" in sent[0][1]
        assert (await client.post("/api/share", json={"kind": "profile"}, headers=hdr(1))).status == 429
        await db.record_reaction(2, 250, 5, 8)
        assert (await client.post("/api/share", json={"kind": "reaction"}, headers=hdr(2))).status == 200
        await db.place_bet(2, 2026, 1, "Qatar Grand Prix", "winner", "d1", "", "", 50, 2.0)
        r = await client.post("/api/share", json={"kind": "bet", "bet_id": 1}, headers=hdr(2))
        assert r.status in (200, 429)  # 429: тот же человек отправил карточку меньше 8 секунд назад
        assert (await client.post("/api/share", json={"kind": "bet", "bet_id": 1}, headers=hdr(3))).status in (404, 429)

        assert (await client.post(f"/api/leagues/{lg['id']}/leave", headers=hdr(2))).status == 200
        assert (await client.get(f"/api/leagues/{lg['id']}", headers=hdr(2))).status == 404
    finally:
        await client.close()
    # без отправителя карточки отключены
    bare = TestClient(TestServer(server.create_app(TOKEN, Database(":memory:"), FakeF1(), "f1testbot")))
    await bare.start_server()
    try:
        assert (await bare.post("/api/share", json={"kind": "profile"}, headers=hdr(1))).status == 503
    finally:
        await bare.close()


def main():
    asyncio.run(test_leagues_db()); print("leagues ok")
    asyncio.run(test_achievements()); print("achievements ok")
    test_sharecards(); print("share cards ok")
    asyncio.run(test_api()); print("api ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
