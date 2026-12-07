"""Повтор гонки: угадай подиум прошедшей гонки. Очки и значки, монет нет."""
import random

DAILY_PLAYS = 5
EXACT_POINTS = 3     # пилот назван на своём месте подиума
PODIUM_POINTS = 1    # пилот на подиуме, но на другом месте


def score(guess, podium):
    """guess, podium: списки id из трёх пилотов. -> (очки, число точных попаданий)"""
    exact = sum(1 for g, p in zip(guess, podium) if g == p)
    near = sum(1 for g, p in zip(guess, podium) if g != p and g in podium)
    return exact * EXACT_POINTS + near * PODIUM_POINTS, exact


async def pick_race(f1, rng=None):
    """Случайная гонка 2010-2024 с полными итогами. -> словарь для клиента + подиум (скрыт) или None."""
    rng = rng or random.Random()
    for _ in range(5):
        season = rng.randint(2010, 2024)
        try:
            races = await f1.get_season_rounds(str(season))
            if not races:
                continue
            race = rng.choice(races)
            data = await f1.get_results_any(str(season), race["round"])
            results = (data or {}).get("Results") or []
            if len(results) < 12 or [r.get("position") for r in results[:3]] != ["1", "2", "3"]:
                continue
            drivers = [{
                "id": r["Driver"]["driverId"],
                "name": f'{r["Driver"]["givenName"]} {r["Driver"]["familyName"]}',
                "team": r["Constructor"]["name"],
                "grid": int(r["grid"]) if str(r.get("grid", "")).isdigit() and int(r["grid"]) > 0 else None,
            } for r in results]
            rng.shuffle(drivers)
            return {"season": str(season), "round": int(race["round"]), "name": race["raceName"], "drivers": drivers,
                    "podium": [r["Driver"]["driverId"] for r in results[:3]]}
        except Exception:
            continue
    return None
