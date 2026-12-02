"""Запуск: python -m tests.test_features  (нужны aiohttp, httpx, python-dotenv)."""
import asyncio
from datetime import timedelta

from aiohttp.test_utils import TestClient, TestServer

from bot.db import Database
from bot.services import fans, ics, progress, quali, title
from bot.services.notifier import Notifier
from bot.utils.dates import parse_dt
from bot.web import server
from tests.test_backend import NOW, QUALI, TOKEN, FakeF1, drv, hdr, make_race, result, sess


def test_title():
    rows = [{"id": "a", "name": "A", "points": 100}, {"id": "b", "name": "B", "points": 90}, {"id": "c", "name": "C", "points": 30}]
    t = title.title_fight(rows, 2, 0)
    assert t["remaining"]["points"] == 50 and t["leader"] == "a" and t["lead"] == 10
    assert [r["alive"] for r in t["rows"]] == [True, True, False]
    assert t["rows"][2]["max_possible"] == 80 and t["rows"][2]["gap"] == 70 and not t["clinched"]
    # спринт добавляет 8 очков, а у команд свои максимумы
    assert title.title_fight(rows, 1, 1)["remaining"]["points"] == 33
    assert title.title_fight(rows, 1, 1, "teams")["remaining"]["points"] == 58
    # титул решён: у второго не хватает очков даже на все оставшиеся
    assert title.title_fight(rows, 0, 0)["clinched"] is True
    assert title.title_fight(rows, 1, 0)["clinched"] is False, "у второго ещё 90 + 25 = 115 возможных очков"
    assert title.title_fight([{"id": "a", "name": "A", "points": 100}, {"id": "b", "name": "B", "points": 70}], 1, 0)["clinched"] is True
    assert title.title_fight([], 3, 0)["rows"] == []
    one = title.title_fight([{"id": "a", "name": "A", "points": 5}], 3, 0)
    assert one["clinched"] is True and one["lead"] == 0


def test_progress():
    def r(i, pts, team="t1"):
        return {"Driver": {**drv(i), "code": f"D{i}"}, "Constructor": {"constructorId": team, "name": team}, "points": str(pts)}
    races = {1: {"raceName": "A", "Results": [r(1, 25), r(2, 18, "t2")]}, 2: {"raceName": "B", "Results": [r(2, 25, "t2"), r(1, 18)]}}
    sprints = {2: {"SprintResults": [r(1, 8)]}, 9: {"SprintResults": [r(1, 8)]}}  # спринт без гонки игнорируется
    p = progress.build_progress(races, sprints)
    assert [x["round"] for x in p["rounds"]] == [1, 2]
    assert [(s["id"], s["pts"]) for s in p["drivers"]] == [("d1", [25, 51]), ("d2", [18, 43])]
    assert [(s["id"], s["pts"]) for s in p["teams"]] == [("t1", [25, 51]), ("t2", [18, 43])]


def test_ics():
    f1 = FakeF1()
    races = [f1.past, f1.future]
    text = ics.build_ics(races, "en")
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert text.count("BEGIN:VEVENT") == 6 and text.count("BEGIN:VALARM") == 6
    assert "UID:2026-2-quali@f1tracker" in text and "TRIGGER:-PT30M" in text
    assert "VALARM" not in ics.build_ics(races, "en", alarm=0)
    ru = ics.build_ics(races, "ru", alarm=15)
    unfolded = ru.replace("\r\n ", "")
    assert "Квалификация" in unfolded and "TRIGGER:-PT15M" in unfolded and "Этап 2" in unfolded
    for line in ru.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line
        line.encode("utf-8").decode("utf-8")  # перенос не разрезал символ
    assert ics._esc("a,b;c\nd\\") == "a\\,b\\;c\\nd\\\\"


def test_fans():
    rows = {r["pos"]: r for r in quali.build_rows(QUALI)}
    assert "взял поул" in fans.quali_note("ru", rows[1]) and "1:21.695" in fans.quali_note("ru", rows[1])
    assert "+0.128 to pole" in fans.quali_note("en", rows[2])
    assert "out in Q2" in fans.quali_note("en", rows[5]) and "выбыл в Q1" in fans.quali_note("ru", rows[6])
    win = fans.race_note("en", result(1, 1, grid=3))
    assert "won the race" in win
    p3 = fans.race_note("ru", dict(result(4, 3, grid=7), points="15"))
    assert "🥉" in p3 and "P3" in p3 and "▲4" in p3 and "+15 очк." in p3, p3
    assert "▼2" in fans.race_note("en", result(2, 8, grid=6))
    assert "pit lane" in fans.race_note("en", dict(result(2, 12), grid="0"))
    dnf = fans.race_note("en", dict(result(3, 15), status="Engine"))
    assert "did not finish: Engine" in dnf
    assert "+1 Lap" not in fans.race_note("en", dict(result(3, 15), status="+1 Lap")).split("did not finish")[0]


async def test_api():
    db = Database(":memory:")
    f1 = FakeF1()

    async def prog():
        races = {1: {"raceName": "A", "Results": [
            {"Driver": drv(i), "Constructor": {"constructorId": f"t{i}", "name": f"T{i}"}, "points": str(30 - i)} for i in (1, 2, 3)]}}
        return progress.build_progress(races)

    f1.get_points_progress = prog
    client = TestClient(TestServer(server.create_app(TOKEN, db, f1, "bot")))
    await client.start_server()
    try:
        r = await client.get("/calendar.ics?lang=ru")  # без авторизации: календарные приложения её не умеют
        assert r.status == 200 and r.content_type == "text/calendar"
        body = await r.text()
        assert "BEGIN:VEVENT" in body and "Квалификация" in body.replace("\r\n ", "")
        assert "TRIGGER:-PT45M" in await (await client.get("/calendar.ics?alarm=45")).text()
        assert "TRIGGER:-PT30M" in await (await client.get("/calendar.ics?alarm=abc&lang=zz")).text()

        f1.standings_round = 1  # зачёт после 1-го этапа: впереди ещё один
        t = await (await client.get("/api/title?kind=drivers", headers=hdr(1))).json()
        assert t["remaining"] == {"races": 1, "sprints": 0, "points": 25} and t["leader"] == "d1"
        alive = {r["id"]: r["alive"] for r in t["rows"]}
        assert alive["d1"] and alive["d2"] and alive["d3"] and not alive["d4"] and not t["clinched"]
        f1.standings_round = 2  # все этапы учтены
        t = await (await client.get("/api/title", headers=hdr(1))).json()
        assert t["remaining"]["races"] == 0 and t["clinched"] is True
        tt = await (await client.get("/api/title?kind=teams", headers=hdr(1))).json()
        assert tt["leader"] == "t1" and tt["rows"][0]["name"] == "Team1"
        assert (await client.get("/api/title?kind=zzz", headers=hdr(1))).status == 400

        pr = await (await client.get("/api/progress?kind=drivers&top=2", headers=hdr(1))).json()
        assert len(pr["series"]) == 2 and pr["series"][0]["id"] == "d1" and pr["rounds"][0]["round"] == 1
        assert (await client.get("/api/progress?top=x", headers=hdr(1))).status == 400
    finally:
        await client.close()


async def test_notifier():
    sent = []

    async def send(uid, text, lang, photo=None, caption=None):
        sent.append((uid, text))

    db = Database(":memory:")
    for uid, name, lang, fav, notify in ((10, "Ru", "ru", "d1", True), (11, "En", "en", "d6", True),
                                         (12, "Muted", "en", "d1", False), (13, "NoFav", "en", None, True)):
        await db.upsert_user(uid, name, None, lang)
        if fav:
            await db.set_favorite(uid, "fav_driver", fav)
        if not notify:
            await db.set_notify(uid, False)
    f1 = FakeF1()
    f1.future = make_race(2, NOW + timedelta(hours=26))
    f1.future["Qualifying"] = sess(NOW + timedelta(minutes=30))
    f1.past = make_race(1, NOW - timedelta(hours=5))
    f1.quali["2026:2"] = dict(f1.future, QualifyingResults=QUALI)
    n = Notifier(db, f1, send, settle_interval=0)

    q_dt = parse_dt(f1.future["Qualifying"])
    await n.tick(q_dt + timedelta(minutes=70))
    mine = lambda uid: [text for u, text in sent if u == uid]  # noqa: E731
    assert any("взял поул" in x for x in mine(10)), mine(10)
    assert any("out in Q1" in x for x in mine(11)), mine(11)
    assert not mine(12) and all("⭐" not in x for x in mine(13)), "без избранного и без уведомлений личных сообщений нет"
    # гонка: победитель получает «выиграл», пилот не из результатов ничего
    assert any("финишировал P2" in x for x in mine(10)), mine(10)
    assert all("finished" not in x and "won" not in x for x in mine(11))
    count = len(sent)
    await n.tick(q_dt + timedelta(minutes=90))
    assert len(sent) == count, "повторов быть не должно"


def _res(i, given, family, nat, team_id, team, q1="", q2="", q3=""):
    return {"position": str(i), "number": str(i), "Q1": q1, "Q2": q2, "Q3": q3,
            "Driver": {"driverId": family.lower(), "code": family[:3].upper(), "permanentNumber": str(i), "givenName": given,
                       "familyName": family, "nationality": nat},
            "Constructor": {"constructorId": team_id, "name": team}}


def test_sessionmsg():
    from bot.services import names, sessionmsg
    res = [
        _res(1, "Andrea Kimi", "Antonelli", "Italian", "mercedes", "Mercedes", "1:22.9", "1:22.0", "1:21.695"),
        _res(2, "George", "Russell", "British", "mercedes", "Mercedes", "1:23.0", "1:22.1", "1:21.823"),
        _res(3, "Lando", "Norris", "British", "mclaren", "McLaren", "1:23.1", "1:22.2", "1:22.175"),
        _res(4, "Oscar", "Piastri", "Australian", "mclaren", "McLaren", "1:23.2", "1:22.3", "1:22.245"),
        _res(5, "Isack", "Hadjar", "French", "red_bull", "Red Bull", "1:23.3", "1:22.4", "1:22.291"),
        _res(6, "Max", "Verstappen", "Dutch", "red_bull", "Red Bull", "1:23.4", "1:22.5", "1:22.332"),
        _res(7, "Nico", "Hülkenberg", "German", "audi", "Audi", "1:23.5", "1:23.367"),
        _res(8, "Sergio", "Pérez", "Mexican", "cadillac", "Cadillac", "1:25.799"),
    ]
    rows = sessionmsg.rows_from_quali(res)
    ru = sessionmsg.format_message("ru", "quali", "Qatar Grand Prix", rows).split("\n")
    assert ru[0] == "⏱ <b>Квалификация</b> — Гран-при Катара", ru[0]
    assert ru[1] == "Поул: 🇮🇹 ⚫ <b>Кими Антонелли</b> (Mercedes) 1:21.695", ru[1]
    assert ru[2] == ""
    assert ru[3:9] == ["🇮🇹 ⚫ К. Антонелли - 1:21.695", "🇬🇧 ⚫ Дж. Расселл - 1:21.823 (+0.128)",
                       "🇬🇧 🟠 Л. Норрис - 1:22.175 (+0.480)", "🇦🇺 🟠 О. Пиастри - 1:22.245 (+0.550)",
                       "🇫🇷 🔵 И. Хаджар - 1:22.291 (+0.596)", "🇳🇱 🔵 М. Ферстаппен - 1:22.332 (+0.637)"], ru[3:9]
    assert ru[9] == "🇩🇪 ⬛ Н. Хюлькенберг - 1:23.367" and ru[10] == "🇲🇽 ⬜ С. Перес - 1:25.799", ru[9:]
    en = sessionmsg.format_message("en", "quali", "Qatar Grand Prix", rows).split("\n")
    assert en[0] == "⏱ <b>Qualifying</b> — Qatar Grand Prix" and en[1].startswith("Pole: 🇮🇹 ⚫ <b>Andrea Kimi Antonelli</b>")
    assert en[3] == "🇮🇹 ⚫ K. Antonelli - 1:21.695" and "Gran-prisi" in sessionmsg.format_message("uz", "quali", "Qatar Grand Prix", rows)
    assert sessionmsg.has_times(rows) and "⏳" not in "\n".join(ru)
    # без времён: сообщение честно говорит об этом, а has_times запрещает рассылку
    blank = sessionmsg.rows_from_quali([_res(1, "Lando", "Norris", "British", "mclaren", "McLaren")])
    assert not sessionmsg.has_times(blank) and "⏳" in sessionmsg.format_message("ru", "quali", "Qatar Grand Prix", blank)
    # гонка: у победителя общее время, у остальных отставание, у выбывших статус
    race = [
        {"position": "1", "status": "Finished", "Time": {"time": "1:27:39.624"}, **{k: v for k, v in _res(1, "Max", "Verstappen", "Dutch", "red_bull", "Red Bull").items() if k in ("Driver", "Constructor")}},
        {"position": "2", "status": "Finished", "Time": {"time": "+0.639"}, **{k: v for k, v in _res(2, "Lando", "Norris", "British", "mclaren", "McLaren").items() if k in ("Driver", "Constructor")}},
        {"position": "3", "status": "Engine", **{k: v for k, v in _res(3, "Oscar", "Piastri", "Australian", "mclaren", "McLaren").items() if k in ("Driver", "Constructor")}},
    ]
    msg = sessionmsg.format_message("ru", "race", "Las Vegas Grand Prix", sessionmsg.rows_from_race(race)).split("\n")
    assert msg[0] == "🏁 <b>Гонка</b> — Гран-при Лас-Вегаса" and msg[1].startswith("Победитель: 🇳🇱 🔵 <b>Макс Ферстаппен</b> (Red Bull) 1:27:39.624")
    assert msg[3:] == ["🇳🇱 🔵 М. Ферстаппен - 1:27:39.624", "🇬🇧 🟠 Л. Норрис - +0.639", "🇦🇺 🟠 О. Пиастри - Engine"], msg
    # практика: порядок по лучшему кругу, пилоты сопоставляются по номеру
    by_number = {1: {"id": "a", "given": "Andrea Kimi", "family": "Antonelli", "nat": "Italian", "team_id": "mercedes", "team": "Mercedes"},
                 2: {"id": "b", "given": "George", "family": "Russell", "nat": "British", "team_id": "mercedes", "team": "Mercedes"}}
    fp = sessionmsg.rows_from_practice([
        {"driver_number": 2, "duration": 82.456}, {"driver_number": 1, "duration": 82.1},
        {"driver_number": 99, "duration": 90.0}, {"driver_number": 3, "duration": None}], by_number)
    assert [r["family"] for r in fp] == ["Antonelli", "Russell", "#99"] and fp[1]["gap"] == "+0.356"
    text = sessionmsg.format_message("ru", "fp1", "Qatar Grand Prix", fp)
    assert text.startswith("⏱ <b>Практика 1</b> — Гран-при Катара\nЛучший круг: 🇮🇹 ⚫") and "🏁 ▫️ #99 - 1:30.000" in text, text
    assert names.short_name("ru", "Unknown", "Nobody") == "U. Nobody" and names.flag("Martian") == "🏁"


async def test_results_flow():
    """Главное правило: пока в источнике нет времён, итоги не уходят; когда появились, уходят один раз."""
    sent = []

    async def send(uid, text, lang, photo=None, caption=None):
        sent.append((uid, text))

    db = Database(":memory:")
    await db.upsert_user(10, "Ru", None, "ru")
    await db.upsert_user(11, "En", None, "en")
    f1 = FakeF1()
    f1.past = make_race(1, NOW - timedelta(days=10))
    f1.quali = {}
    f1.future = make_race(2, NOW + timedelta(hours=46))          # FP1 был 2 часа назад
    f1.quali["2026:2"] = None
    fp1_start = parse_dt(dict(f1.future)["FirstPractice"])
    n = Notifier(db, f1, send, settle_interval=0)

    await n.tick(NOW)
    assert not sent, "данных нет: ничего не отправляем"
    f1.practice = {"2026:2:fp1": [{"pos": 1, "id": "", "given": "", "family": "#5", "nat": "", "team_id": "", "team": "", "text": "", "gap": "", "timed": False}]}
    await n.tick(NOW + timedelta(minutes=1))
    assert not sent, "порядок есть, а времён нет: ничего не отправляем"
    rows = [{"pos": 1, "id": "a", "given": "Kimi", "family": "Antonelli", "nat": "Italian", "team_id": "mercedes", "team": "Mercedes", "text": "1:22.100", "gap": "", "timed": True}]
    f1.practice["2026:2:fp1"] = rows
    await n.tick(NOW + timedelta(minutes=2))
    assert {u for u, _ in sent} == {10, 11}, sent
    ru = next(x for u, x in sent if u == 10)
    assert ru.startswith("⏱ <b>Практика 1</b> — Test GP 2") and "1:22.100" in ru
    count = len(sent)
    await n.tick(NOW + timedelta(minutes=10))
    await n.tick(NOW + timedelta(minutes=20))
    assert len(sent) == count, "повторной отправки быть не должно"
    # перезапуск бота: отметка в базе не даёт отправить то же самое снова
    n2 = Notifier(db, f1, send, settle_interval=0)
    await n2.tick(NOW + timedelta(minutes=30))
    assert len(sent) == count, "после перезапуска повтора быть не должно"
    # окно ожидания практики 12 часов: если итоги появились позже, они уже не нужны
    f1.future["SecondPractice"] = sess(NOW - timedelta(hours=14))   # закончилась 13 часов назад
    f1.practice["2026:2:fp2"] = rows
    await n.tick(NOW + timedelta(minutes=40))
    assert len(sent) == count and all("Практика 2" not in x for _, x in sent), "слишком старые итоги не шлём"
    f1.future["SecondPractice"] = sess(NOW - timedelta(hours=3))    # а свежая практика уходит
    await Notifier(db, f1, send, settle_interval=0).tick(NOW + timedelta(minutes=41))
    assert any("Практика 2" in x for _, x in sent) and len(sent) == count + 2


async def test_practice_source():
    import httpx
    from bot.services.f1_client import F1Client
    from bot.services.openf1 import OpenF1Client

    fp_start = NOW - timedelta(hours=3)
    asked = []

    def handler(request):
        asked.append(request.url.path)
        if request.url.path.endswith("/sessions"):
            assert request.url.params["session_name"] == "Practice 1"
            return httpx.Response(200, json=[{"session_key": 3, "date_start": "2026-03-01T04:00:00+00:00"},
                                             {"session_key": 7, "date_start": fp_start.isoformat()}])
        if request.url.params["session_key"] != "7":
            return httpx.Response(404)
        return httpx.Response(200, json=[{"driver_number": 5, "duration": 81.5}, {"driver_number": 6, "duration": 81.2},
                                         {"driver_number": 77, "duration": None}])

    race = make_race(9, fp_start + timedelta(days=2))
    race["FirstPractice"] = sess(fp_start)

    def standing(number, nat, team):
        return {"position": str(number), "points": "10", "wins": "0",
                "Driver": dict(drv(number), permanentNumber=str(number), nationality=nat, familyName=f"F{number}", givenName="N"),
                "Constructors": [{"constructorId": team, "name": team.title()}]}

    async def fake_get(path):
        if path.startswith("/current.json"):
            return {"RaceTable": {"Races": [race]}}
        if path.startswith("/current/driverStandings"):
            return {"StandingsTable": {"StandingsLists": [{"round": "8", "DriverStandings": [standing(5, "British", "mclaren"), standing(6, "Italian", "ferrari")]}]}}
        raise AssertionError(path)

    client = F1Client(openf1=OpenF1Client(transport=httpx.MockTransport(handler)))
    client._get = fake_get
    rows = await client.get_practice_rows("2026", "9", "fp1")
    assert [(r["family"], r["text"], r["gap"], r["nat"]) for r in rows] == [("F6", "1:21.200", "", "Italian"), ("F5", "1:21.500", "+0.300", "British")], rows
    assert await client.get_practice_rows("2026", "9", "fp3") is None, "у этой практики нет времени старта в расписании"
    assert await client.get_practice_rows("2026", "9", "quali") is None
    await client.close()


def main():
    test_title(); print("title ok")
    test_progress(); print("progress ok")
    test_ics(); print("ics ok")
    test_fans(); print("fans ok")
    asyncio.run(test_api()); print("api ok")
    asyncio.run(test_notifier()); print("notifier-fans ok")
    test_sessionmsg(); print("sessionmsg ok")
    asyncio.run(test_results_flow()); print("results-flow ok")
    asyncio.run(test_practice_source()); print("practice-source ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
