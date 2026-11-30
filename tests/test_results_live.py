"""Запуск: python -m tests.test_results_live  (только стандартная библиотека)."""
from datetime import datetime, timezone

from bot.services import live, results

NOW = datetime(2026, 11, 29, 14, 30, tzinfo=timezone.utc)


def drv(i):
    return {"driverId": f"d{i}", "code": f"D{i}", "permanentNumber": str(i),
            "givenName": "N", "familyName": f"F{i}", "nationality": "X"}


def row(i, pos, pos_text, status, time=None, laps="57", points="0"):
    r = {"position": str(pos), "positionText": pos_text, "status": status, "laps": laps, "grid": "0",
         "points": points, "Driver": drv(i), "Constructor": {"constructorId": "t", "name": "T"}}
    if time:
        r["Time"] = {"time": time}
    return r


def test_results():
    rows = results.race_rows([
        row(1, 1, "1", "Finished", "1:30:00.000", points="25"),
        row(2, 2, "2", "+1 Lap"),
        row(3, 3, "R", "Engine"),
        row(4, 4, "D", "Disqualified"),
        row(5, 5, "W", "Did not start", laps="0"),
    ])
    assert [r["kind"] for r in rows] == ["finished", "finished", "dnf", "dsq", "dns"], rows
    assert rows[0]["time"] == "1:30:00.000" and rows[0]["points"] == 25
    assert rows[1]["time"] == "" and rows[1]["status"] == "+1 Lap"
    assert rows[0]["grid"] is None  # grid "0" не показываем числом
    no_points = results.race_rows([{k: v for k, v in row(1, 1, "1", "Finished").items() if k != "points"}])
    assert no_points[0]["points"] is None
    q = results.quali_rows([
        {"position": "2", "Driver": drv(2), "Constructor": {"constructorId": "t", "name": "T"}, "Q1": "1:20.1", "Q2": "1:19.9", "Q3": ""},
        {"position": "1", "Driver": drv(1), "Constructor": {"constructorId": "t", "name": "T"}, "Q1": "1:20.0", "Q2": "1:19.5", "Q3": "1:19.0"},
    ])
    assert [r["pos"] for r in q] == [1, 2] and q[1]["q3"] is None
    print("results ok")


def test_live():
    session = {"session_key": 9, "session_name": "Race", "session_type": "Race",
               "date_start": "2026-11-29T13:00:00+00:00", "date_end": "2026-11-29T15:00:00+00:00"}
    drivers = [
        {"driver_number": 1, "name_acronym": "AAA", "full_name": "A A", "team_name": "T1", "team_colour": "3671C6"},
        {"driver_number": 2, "name_acronym": "BBB", "full_name": "B B", "team_name": "T2", "team_colour": ""},
    ]
    positions = [
        {"driver_number": 1, "position": 2, "date": "2026-11-29T14:00:00"},
        {"driver_number": 1, "position": 1, "date": "2026-11-29T14:10:00"},
        {"driver_number": 2, "position": 2, "date": "2026-11-29T14:10:00"},
    ]
    intervals = [{"driver_number": 2, "gap_to_leader": 1.234, "interval": 1.234, "date": "2026-11-29T14:10:00"}]
    laps = [
        {"driver_number": 1, "lap_number": 1, "lap_duration": 90.0, "duration_sector_1": 30.0, "duration_sector_2": 30.0, "duration_sector_3": 30.0},
        {"driver_number": 1, "lap_number": 2, "lap_duration": 89.5, "duration_sector_1": 29.9, "duration_sector_2": 30.1, "duration_sector_3": 29.5},
        {"driver_number": 2, "lap_number": 1, "lap_duration": 91.0, "duration_sector_1": 30.5, "duration_sector_2": 30.5, "duration_sector_3": 30.0},
        {"driver_number": 2, "lap_number": 2, "lap_duration": None},
    ]
    stints = [{"driver_number": 1, "stint_number": 1, "compound": "MEDIUM", "lap_start": 1, "tyre_age_at_start": 0}]
    snap = live.build_snapshot(session, drivers, positions, intervals, laps, stints, [], NOW)
    assert snap["status"] == "LIVE" and snap["lap"] == 2 and snap["total_laps"] is None
    a, b = snap["rows"]
    assert (a["code"], a["pos"], a["best_lap"], a["last_lap"]) == ("AAA", 1, 89.5, 89.5)
    assert a["sectors"] == ["best", "slow", "best"], a["sectors"]
    assert a["color"] == "#3671C6" and b["color"] is None
    assert a["tyre"] == "MEDIUM" and a["tyre_age"] == 2 and b["tyre"] is None
    assert b["gap"] == 1.234 and a["gap"] is None and b["last_lap"] == 91.0
    # статус трассы
    ctl = [
        {"date": "2026-11-29T14:01:00", "category": "SafetyCar", "message": "SAFETY CAR DEPLOYED"},
        {"date": "2026-11-29T14:05:00", "category": "Flag", "flag": "YELLOW", "scope": "Sector", "message": "x"},
    ]
    assert live.build_snapshot(session, drivers, positions, [], [], [], ctl, NOW)["status"] == "SAFETY CAR"
    ctl.append({"date": "2026-11-29T14:08:00", "category": "Flag", "flag": "RED", "scope": "Track", "message": "RED FLAG"})
    assert live.build_snapshot(session, drivers, positions, [], [], [], ctl, NOW)["status"] == "RED FLAG"
    # сессия закончилась
    late = datetime(2026, 11, 29, 16, 0, tzinfo=timezone.utc)
    assert live.build_snapshot(session, drivers, positions, [], [], [], ctl, late)["status"] == "FINISHED"
    # выбор сессии
    s2 = dict(session, session_key=10, date_start="2026-11-30T10:00:00+00:00")
    assert live.pick_session([session, s2], NOW)["session_key"] == 9
    assert live.pick_session([s2], NOW) is None
    print("live ok")


if __name__ == "__main__":
    test_results()
    test_live()
