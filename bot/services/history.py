"""«Эта неделя в истории Ф1»: гонки прошлых лет, прошедшие в ближайшие к сегодняшнему числу дни."""
import asyncio
from datetime import date

FROM_YEAR, TO_YEAR = 2000, 2025
WINDOW_DAYS = 4


def near(race_date, today, window=WINDOW_DAYS):
    """На сколько дней дата гонки отстоит от сегодняшнего числа в её году (None, если дальше окна)."""
    try:
        d = date.fromisoformat(race_date)
    except ValueError:
        return None
    try:
        twin = date(d.year, today.month, today.day)
    except ValueError:  # 29 февраля в невисокосном году
        twin = date(d.year, today.month, 28)
    gap = abs((d - twin).days)
    return gap if gap <= window else None


async def this_week(f1, today, limit=3):
    seasons = list(range(TO_YEAR, FROM_YEAR - 1, -1))
    results = await asyncio.gather(*(f1.get_season_rounds(str(y)) for y in seasons), return_exceptions=True)
    found = []
    for races in results:
        if isinstance(races, Exception):
            continue
        for r in races:
            gap = near(r["date"], today)
            if gap is not None:
                found.append((gap, r))
    found.sort(key=lambda x: (x[0], -int(x[1]["season"])))
    out = []
    for gap, r in found[:limit]:
        try:
            data = await f1.get_results_any(r["season"], r["round"])
            first = ((data or {}).get("Results") or [None])[0]
        except Exception:
            first = None
        if not first:
            continue
        out.append({"season": r["season"], "round": int(r["round"]), "name": r["raceName"], "date": r["date"],
                    "winner": f'{first["Driver"]["givenName"]} {first["Driver"]["familyName"]}',
                    "team": first["Constructor"]["name"], "years_ago": today.year - int(r["season"])})
    return out
