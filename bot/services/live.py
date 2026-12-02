"""Снимок живого хронометража из сырых данных OpenF1 (чистая функция, без сети).

Ничего не выдумываем: если поля нет в данных, оно None, и интерфейс покажет прочерк.
"""
from datetime import datetime, timezone

EPS = 1e-6


def _dt(value):
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _latest(rows):
    """{driver_number: последняя по дате запись}."""
    out = {}
    for r in rows:
        n = r.get("driver_number")
        if not isinstance(n, int):
            continue
        cur = out.get(n)
        if cur is None or str(r.get("date", "")) >= str(cur.get("date", "")):
            out[n] = r
    return out


def track_state(control):
    """green | yellow | red | sc | vsc по сообщениям race_control (только общетрассовые)."""
    state = "green"
    for m in sorted(control, key=lambda x: str(x.get("date", ""))):
        cat = m.get("category")
        flag = str(m.get("flag") or "").upper()
        msg = str(m.get("message") or "").upper()
        if cat == "SafetyCar":
            if "VIRTUAL" in msg:
                if "DEPLOYED" in msg:
                    state = "vsc"
                elif "ENDING" in msg:
                    state = "green"
            elif "DEPLOYED" in msg:
                state = "sc"
        elif cat == "Flag":
            scope = m.get("scope")
            if flag == "RED":
                state = "red"
            elif flag in ("YELLOW", "DOUBLE YELLOW") and scope == "Track":
                state = "yellow"
            elif flag in ("GREEN", "CLEAR") and scope in (None, "Track"):
                state = "green"
    return state


STATUS_LABEL = {
    "green": "LIVE", "yellow": "YELLOW FLAG", "red": "RED FLAG",
    "sc": "SAFETY CAR", "vsc": "VIRTUAL SAFETY CAR",
}


def _sector_class(value, driver_best, session_best, driver_count=2):
    """Цвета как на официальном тайминге: best = фиолетовый (лучший в сессии), pb = зелёный (личный рекорд),
    slow = жёлтый (медленнее личного рекорда), base = белый (сравнивать пока не с чем)."""
    if value is None:
        return None
    if session_best is not None and abs(value - session_best) < EPS:
        return "best"
    if driver_count < 2:
        return "base"
    if driver_best is not None and abs(value - driver_best) < EPS:
        return "pb"
    return "slow"


def build_snapshot(session, drivers, positions, intervals, laps, stints, control, now=None):
    now = now or datetime.now(timezone.utc)
    start, end = _dt(session.get("date_start")), _dt(session.get("date_end"))
    finished = bool(end and end < now)
    names = {d["driver_number"]: d for d in drivers if isinstance(d.get("driver_number"), int)}

    pos = _latest(positions)
    gaps = _latest(intervals)

    by_driver, sector_best = {}, [None, None, None]
    for lap in laps:
        n = lap.get("driver_number")
        if not isinstance(n, int):
            continue
        by_driver.setdefault(n, []).append(lap)
        for i in range(3):
            v = _num(lap.get(f"duration_sector_{i + 1}"))
            if v and (sector_best[i] is None or v < sector_best[i]):
                sector_best[i] = v

    stint_by = {}
    for s in stints:
        n = s.get("driver_number")
        if isinstance(n, int) and (n not in stint_by or (s.get("stint_number") or 0) >= (stint_by[n].get("stint_number") or 0)):
            stint_by[n] = s

    numbers = set(pos) | set(names)
    rows = []
    for n in numbers:
        info = names.get(n, {})
        mine = by_driver.get(n, [])
        timed = [l for l in mine if _num(l.get("lap_duration"))]
        last = max(timed, key=lambda l: l.get("lap_number") or 0) if timed else None
        best = min((l["lap_duration"] for l in timed), default=None)
        driver_sector_best = [
            min((l[f"duration_sector_{i + 1}"] for l in mine if _num(l.get(f"duration_sector_{i + 1}"))), default=None)
            for i in range(3)
        ]
        sectors = []
        for i in range(3):
            v = _num(last.get(f"duration_sector_{i + 1}")) if last else None
            seen = sum(1 for l in mine if _num(l.get(f"duration_sector_{i + 1}")))
            sectors.append(_sector_class(v, driver_sector_best[i], sector_best[i], seen))
        cur_lap = max((l.get("lap_number") or 0 for l in mine), default=None)
        st = stint_by.get(n)
        age = None
        if st and cur_lap and _num(st.get("lap_start")) is not None:
            age = (_num(st.get("tyre_age_at_start")) or 0) + cur_lap - st["lap_start"] + 1
        colour = str(info.get("team_colour") or "").strip("#")
        g = gaps.get(n, {})
        rows.append({
            "pos": _num((pos.get(n) or {}).get("position")),
            "number": n,
            "code": info.get("name_acronym") or str(n),
            "name": info.get("full_name") or "",
            "team": info.get("team_name") or "",
            "color": f"#{colour}" if len(colour) == 6 else None,
            "gap": g.get("gap_to_leader"),
            "interval": g.get("interval"),
            "last_lap": _num(last.get("lap_duration")) if last else None,
            "best_lap": best,
            "sectors": sectors,
            "tyre": (st or {}).get("compound") or None,
            "tyre_age": age,
            "lap": cur_lap,
        })
    rows.sort(key=lambda r: (r["pos"] is None, r["pos"] or 0, r["number"]))
    leader_lap = max((r["lap"] or 0 for r in rows), default=0) or None

    state = track_state(control)
    if finished:
        status = "FINISHED"
    else:
        status = STATUS_LABEL[state]
    return {
        "available": True,
        "session": {
            "key": session.get("session_key"),
            "name": session.get("session_name") or "",
            "type": session.get("session_type") or "",
            "country": session.get("country_name") or "",
            "circuit": session.get("circuit_short_name") or "",
            "start": start.strftime("%Y-%m-%dT%H:%M:%SZ") if start else None,
            "end": end.strftime("%Y-%m-%dT%H:%M:%SZ") if end else None,
        },
        "status": status,
        "lap": leader_lap,
        "total_laps": None,  # OpenF1 общее число кругов не отдаёт
        "updated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": rows,
    }


def pick_session(sessions, now=None):
    """Идёт сейчас или последняя начавшаяся сессия; None, если ни одной ещё не было."""
    now = now or datetime.now(timezone.utc)
    started = [s for s in sessions if _dt(s.get("date_start")) and _dt(s["date_start"]) <= now]
    if not started:
        return None
    return max(started, key=lambda s: _dt(s["date_start"]))
