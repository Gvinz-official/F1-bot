"""Контент Ф1: погода, пит-стопы, сравнение, прогноз сезона. Запуск: python -m tests.test_content"""
import asyncio
from datetime import date, timedelta

from bot.db import Database
from bot.services import compare, pitstops, weather


def test_weather():
    assert weather.kind_for(0) == "clear" and weather.kind_for(95) == "storm" and weather.kind_for(None) == "cloudy"
    today = date(2026, 6, 1)
    assert weather.window([date(2026, 6, 5), date(2026, 6, 7)], today)[2] == "ok"
    assert weather.window([date(2026, 7, 5), date(2026, 7, 7)], today)[2] == "too_early"
    assert weather.window([date(2026, 5, 5), date(2026, 5, 7)], today)[2] == "past"
    calls = []

    async def fake(params):
        calls.append(params)
        return {"daily": {"time": ["2026-06-07"], "temperature_2m_max": [24.6], "temperature_2m_min": [14.1],
                          "precipitation_probability_max": [60], "wind_speed_10m_max": [18.2], "weather_code": [63]}}
    client = weather.WeatherClient(get_json=fake)
    race = {"date": "2026-06-07", "Circuit": {"Location": {"lat": "41.57", "long": "2.26"}},
            "Qualifying": {"date": "2026-06-06"}}
    res = asyncio.run(client.weekend(race, today=today))
    assert res["status"] == "ok" and res["days"][0]["kind"] == "rain" and res["days"][0]["rain"] == 60
    asyncio.run(client.weekend(race, today=today))
    assert len(calls) == 1, "второй запрос должен прийти из кэша"
    far = asyncio.run(client.weekend(race, today=today - timedelta(days=60)))
    assert far["status"] == "too_early" and far["days"] == [] and len(calls) == 1


def test_pitstops():
    assert pitstops.parse_duration("21.862") == 21.862 and pitstops.parse_duration("1:02.5") == 62.5
    assert pitstops.parse_duration("x") is None
    stops = [{"driverId": "a", "lap": "10", "duration": "22.5"}, {"driverId": "b", "lap": "12", "duration": "21.9"},
             {"driverId": "a", "lap": "30", "duration": "23.0"}, {"driverId": "b", "lap": "5", "duration": "1:30.0"},
             {"driverId": "c", "lap": "x", "duration": "bad"}]
    s = pitstops.summarize(stops, {"a": "A", "b": "B"})
    assert s["total"] == 4 and s["fastest"][0]["id"] == "b" and s["fastest"][0]["sec"] == 21.9
    assert all(f["sec"] < 60 for f in s["fastest"])
    assert pitstops.summarize([], {})["total"] == 0


def test_compare():
    a = {"standing": {"pos": 1, "points": 200, "wins": 5}, "season": {"podiums": 7, "poles": 2}, "career": None}
    b = {"standing": {"pos": 2, "points": 180, "wins": 5}, "season": {"podiums": 6, "poles": 4}, "career": None}
    rows = {r["key"]: r for r in compare.build_compare(a, b)}
    assert rows["pos"]["better"] == "a" and rows["points"]["better"] == "a"
    assert rows["wins"]["better"] is None and rows["poles"]["better"] == "b" and "titles" not in rows
    prog = {"drivers": [{"id": "a", "pts": [25, 40, 40]}, {"id": "b", "pts": [18, 43, 58]}]}
    h = compare.points_head_to_head(prog, "a", "b")
    assert (h["a"], h["b"], h["tie"], h["rounds"]) == (1, 2, 0, 3), h
    assert compare.points_head_to_head(prog, "a", "zzz") is None


async def test_season_picks():
    db = Database(":memory:")
    await db.upsert_user(1, "U1", None, "en")
    await db.upsert_user(2, "U2", None, "en")
    c0 = (await db.get_user(1))["coins"]
    assert await db.place_season_pick(1, 2026, "drivers", "norris", 300) == "ok"
    assert await db.place_season_pick(1, 2026, "drivers", "piastri", 300) == "duplicate"
    assert await db.place_season_pick(2, 2026, "drivers", "piastri", 200) == "ok"
    assert (await db.user_season_pick(1, 2026, "drivers"))["pick"] == "norris"
    assert len(await db.open_season_picks(2026)) == 2
    assert await db.settle_season_pick(1, 2026, "drivers", True)
    assert not await db.settle_season_pick(1, 2026, "drivers", True), "повторная выплата недопустима"
    assert (await db.get_user(1))["coins"] == c0 + 300
    assert await db.settle_season_pick(2, 2026, "drivers", False)
    assert (await db.get_user(2))["coins"] == c0 and not await db.open_season_picks(2026)


def main():
    test_weather(); print("weather ok")
    test_pitstops(); print("pitstops ok")
    test_compare(); print("compare ok")
    asyncio.run(test_season_picks()); print("season picks ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
