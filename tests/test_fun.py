"""Межсезонье: викторина, повтор гонки, история, итоги сезона. Запуск: python -m tests.test_fun"""
import asyncio
import json
from datetime import date

from bot.db import Database
from bot.services import achievements, history, quiz, quizbank, replay, wrapped


def test_bank():
    ids = [q["id"] for q in quizbank.POOL]
    assert len(ids) == len(set(ids)) >= 140
    for q in quizbank.POOL:
        assert len(q["opts"]) == 4 and set(q["q"]) == set(quizbank.LANGS), q["id"]
        for lang in quizbank.LANGS:
            assert q["q"][lang].strip()
            assert len({o[lang] for o in q["opts"]}) == 4, (q["id"], lang)
    # проверенные факты из банка
    assert quizbank.CHAMPIONS[2008] == "Lewis Hamilton" and quizbank.CHAMPIONS[1994] == "Michael Schumacher"
    assert len(quizbank.CHAMPIONS) == 55


def test_day_set():
    a = asyncio.run(quiz.build_day("2026-12-09"))
    b = asyncio.run(quiz.build_day("2026-12-09"))
    assert a == b, "набор дня зависит только от даты"
    assert len(a["qs"]) == quiz.PER_DAY
    for q in a["qs"]:
        assert 0 <= q["correct"] < 4
        for lang in quizbank.LANGS:
            assert len(q["opts"][lang]) == 4
        src = next(x for x in quizbank.POOL if x["id"] == q["id"])
        assert q["opts"]["en"][q["correct"]] == src["opts"][0]["en"], "верный ответ не потерялся при перемешивании"
    seen = []
    for n in range(70):
        day = date.fromordinal(date(2026, 12, 9).toordinal() + n).isoformat()
        seen += [q["id"] for q in quiz._static_for(day, 2)]
    assert len(seen) == len(set(seen)), "в пределах банка вопросы не повторяются"
    view = quiz.public_view(a, "ru", {})
    assert all("answer" not in v for v in view), "до ответа верный вариант клиенту не отдаём"
    assert "answer" in quiz.public_view(a, "ru", {0: {"choice": 1, "correct": 0, "reward": 0}})[0]


class FakeF1:
    def __init__(self, ok=True):
        self.ok = ok

    async def get_season_rounds(self, season):
        if not self.ok:
            raise RuntimeError("down")
        return [{"round": "3", "raceName": "Italian Grand Prix", "date": f"{season}-09-05", "season": season}]

    async def get_results_any(self, season, rnd):
        names = ["Ann", "Bob", "Cid", "Dan", "Eve", "Fay", "Gus", "Hal", "Ian", "Jon", "Kit", "Lou"]
        return {"Results": [{"position": str(i + 1), "grid": str(i + 2),
                             "Driver": {"driverId": n.lower(), "givenName": n, "familyName": "X"},
                             "Constructor": {"name": "T"}} for i, n in enumerate(names)]}


def test_archive_and_fallback():
    q = asyncio.run(quiz.archive_question(FakeF1(), "2026-12-09"))
    assert q and q["opts"][0]["en"].endswith("X") and len({o["en"] for o in q["opts"]}) == 4
    assert q["opts"][0]["en"] == "Ann X", "первый вариант в банке всегда верный: победитель"
    day = asyncio.run(quiz.build_day("2026-12-09", FakeF1()))
    assert day["qs"][-1]["id"].startswith("a-")
    down = asyncio.run(quiz.build_day("2026-12-09", FakeF1(ok=False)))
    assert len(down["qs"]) == 3 and not down["qs"][-1]["id"].startswith("a-"), "без архива берём вопрос из банка"


def test_replay_score_and_pick():
    assert replay.score(["a", "b", "c"], ["a", "b", "c"]) == (9, 3)
    assert replay.score(["b", "a", "c"], ["a", "b", "c"]) == (5, 1)
    assert replay.score(["x", "y", "z"], ["a", "b", "c"]) == (0, 0)
    assert replay.score(["a", "x", "b"], ["a", "b", "c"]) == (4, 1)
    race = asyncio.run(replay.pick_race(FakeF1()))
    assert race["podium"] == ["ann", "bob", "cid"] and len(race["drivers"]) == 12
    assert race["drivers"][0]["grid"] is not None
    assert asyncio.run(replay.pick_race(FakeF1(ok=False))) is None


def test_history():
    today = date(2026, 12, 8)
    assert history.near("2019-12-06", today) == 2 and history.near("2020-12-13", today) is None and history.near("2019-12-01", today) is None
    assert history.near("2023-03-01", date(2024, 2, 29)) is not None, "29 февраля не ломает сравнение"
    items = asyncio.run(history.this_week(FakeF1(), date(2026, 9, 6)))
    assert items and items[0]["winner"] == "Ann X" and items[0]["years_ago"] >= 1


async def test_db():
    db = Database(":memory:")
    for i in (1, 2, 3):
        await db.upsert_user(i, f"U{i}", None, "en")
    c0 = (await db.get_user(1))["coins"]
    assert await db.save_quiz_day("2026-12-09", "A") == "A" and await db.save_quiz_day("2026-12-09", "B") == "A"
    assert await db.record_quiz_answer(1, "d", 0, 2, True, 20) == ("ok", c0 + 20)
    assert await db.record_quiz_answer(1, "d", 0, 1, True, 20) == ("duplicate", None), "второй ответ не платит"
    assert (await db.record_quiz_answer(1, "d", 1, 0, False, 20)) == ("ok", c0 + 20)
    for i in range(2):
        await db.record_quiz_answer(2, "d", i, 0, True, 20)
    await db.record_quiz_answer(2, "d", 2, 0, True, 20)
    assert (await db.quiz_totals(2)) == {"answered": 3, "correct": 3}
    board = await db.leaderboard("quiz", None, 10)
    assert [(r["id"], r["value"]) for r in board] == [(2, 3), (1, 1)]
    assert await db.user_rank(1, "quiz") == 2 and await db.user_rank(3, "quiz") is None
    assert [r["id"] for r in await db.leaderboard("quiz", [1], 10)] == [1]
    # значки
    stats = await db.achievement_stats(2)
    assert stats["quiz_perfect"] == 1 and "quiz_perfect" in achievements.evaluate(stats)
    await db.record_replay(3, "d", "2020", 5, 9, 3)
    await db.record_replay(3, "d", "2021", 6, 2, 0)
    assert await db.replay_today(3, "d") == 2 and (await db.replay_totals(3)) == {"plays": 2, "points": 11, "best_exact": 3}
    assert "replay_perfect" in achievements.evaluate(await db.achievement_stats(3))
    # итоги сезона
    await db.place_bet(1, "2026", 1, "R1", "winner", "x", "x", "", 100, 2.0)
    await db.place_bet(1, "2026", 2, "R2", "winner", "y", "y", "", 50, 3.0)
    with db._store._db.tx() as c:
        c.run("UPDATE bets SET status='won', payout=200 WHERE round=1")
        c.run("UPDATE bets SET status='lost', payout=0 WHERE round=2")
    w = wrapped.build(await db.wrapped_stats(1, "2026"), await db.quiz_totals(1), await db.replay_totals(1), "2026")
    assert w["bets"]["won"] == 1 and w["bets"]["lost"] == 1 and w["bets"]["win_rate"] == 50
    assert w["bets"]["net"] == 200 - 150 and w["bets"]["best_payout"] == 200 and not w["empty"]
    empty = wrapped.build(await db.wrapped_stats(3, "2026"), await db.quiz_totals(3), await db.replay_totals(3), "2026")
    assert not empty["empty"], "повторы тоже считаются активностью"
    fresh = Database(":memory:")
    await fresh.upsert_user(9, "N", None, "en")
    assert wrapped.build(await fresh.wrapped_stats(9, "2026"), await fresh.quiz_totals(9), await fresh.replay_totals(9), "2026")["empty"]


async def test_api():
    try:
        from aiohttp.test_utils import TestClient, TestServer
        from bot.web import server
        from tests.test_security import TOKEN, sign
    except ImportError:
        print("api: aiohttp не установлен, пропуск")
        return
    db = Database(":memory:")
    client = TestClient(TestServer(server.create_app(TOKEN, db, FakeF1(), "bot")))
    await client.start_server()
    hdr = lambda uid=5: {"Authorization": "tma " + sign({"id": uid, "first_name": "X"})}
    try:
        r = await client.get("/api/quiz", headers=hdr())
        d = await r.json()
        assert r.status == 200 and len(d["questions"]) == 3 and all("answer" not in q for q in d["questions"])
        assert "correct" not in json.dumps(d["questions"]), "ответы не утекают"
        day = d["day"]
        stored = json.loads(await db.quiz_day(day))
        right = stored["qs"][0]["correct"]
        a = await (await client.post("/api/quiz/answer", json={"idx": 0, "choice": right}, headers=hdr())).json()
        assert a["correct"] and a["reward"] == quiz.REWARD
        assert (await client.post("/api/quiz/answer", json={"idx": 0, "choice": right}, headers=hdr())).status == 409
        assert (await client.post("/api/quiz/answer", json={"idx": 9, "choice": 0}, headers=hdr())).status == 400
        assert (await client.post("/api/quiz/answer", json={"idx": 1, "choice": "0"}, headers=hdr())).status == 400
        # повтор гонки
        n = await (await client.post("/api/replay/new", json={}, headers=hdr())).json()
        ids = [x["id"] for x in n["drivers"]]
        assert len(ids) == 12 and "podium" not in json.dumps(n)
        assert (await client.post("/api/replay/guess", json={"token": n["token"], "guess": ids[:2]}, headers=hdr())).status == 400
        assert (await client.post("/api/replay/guess", json={"token": n["token"], "guess": ["ann", "ann", "bob"]}, headers=hdr())).status == 400
        assert (await client.post("/api/replay/guess", json={"token": n["token"], "guess": ["ann", "bob", "cid"]}, headers=hdr(6))).status == 400, "чужой токен"
        g = await (await client.post("/api/replay/guess", json={"token": n["token"], "guess": ["ann", "bob", "cid"]}, headers=hdr())).json()
        assert g["points"] == 9 and g["exact"] == 3 and "replay_perfect" in g["new"]
        assert (await client.post("/api/replay/guess", json={"token": n["token"], "guess": ["ann", "bob", "cid"]}, headers=hdr())).status == 400, "токен одноразовый"
        for _ in range(replay.DAILY_PLAYS - 1):
            assert (await client.post("/api/replay/new", json={}, headers=hdr())).status == 200
        assert (await client.post("/api/replay/new", json={}, headers=hdr())).status == 429
        assert (await client.get("/api/history", headers=hdr())).status == 200
        w = await (await client.get("/api/wrapped", headers=hdr())).json()
        assert w["quiz"]["correct"] == 1 and w["replay"]["plays"] == 1
        assert (await client.get("/api/leaderboard?scope=global&board=quiz", headers=hdr())).status == 200
        assert (await client.get("/api/leaderboard?scope=global&board=evil", headers=hdr())).status == 400
    finally:
        await client.close()


def main():
    test_bank(); print("bank ok")
    test_day_set(); print("day set ok")
    test_archive_and_fallback(); print("archive ok")
    test_replay_score_and_pick(); print("replay ok")
    test_history(); print("history ok")
    asyncio.run(test_db()); print("db ok")
    asyncio.run(test_api()); print("api ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
