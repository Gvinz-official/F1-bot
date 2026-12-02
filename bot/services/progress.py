"""Набор очков по этапам: накопительные суммы для графика."""
from bot.services.models import num


def build_progress(races, sprints=None):
    """races, sprints: {номер этапа: гонка Jolpica с полем Results или SprintResults}.
    -> {'rounds': [...], 'drivers': [...], 'teams': [...]} (каждая серия: накопленные очки по этапам)."""
    sprints = sprints or {}
    rounds = sorted(races)
    drivers, teams = {}, {}

    def add(store, key, meta, rnd, points):
        entry = store.setdefault(key, dict(meta, pts={}))
        entry.update(meta)  # последняя команда пилота актуальнее
        entry["pts"][rnd] = entry["pts"].get(rnd, 0) + points

    for source, field in ((races, "Results"), (sprints, "SprintResults")):
        for rnd, race in source.items():
            if rnd not in races:
                continue  # спринт без результатов основной гонки на график не берём
            for r in race.get(field, []):
                d, c = r["Driver"], r["Constructor"]
                points = num(r.get("points"))
                add(drivers, d["driverId"], {
                    "id": d["driverId"], "code": d.get("code") or d["familyName"][:3].upper(),
                    "name": f'{d["givenName"]} {d["familyName"]}', "team_id": c["constructorId"],
                }, rnd, points)
                add(teams, c["constructorId"], {"id": c["constructorId"], "name": c["name"], "team_id": c["constructorId"]}, rnd, points)

    def finish(store):
        out = []
        for entry in store.values():
            total, cumulative = 0, []
            for rnd in rounds:
                total += entry["pts"].get(rnd, 0)
                cumulative.append(total)
            item = {k: v for k, v in entry.items() if k != "pts"}
            item["pts"] = cumulative
            out.append(item)
        return sorted(out, key=lambda s: -s["pts"][-1] if s["pts"] else 0)

    return {
        "rounds": [{"round": r, "name": races[r].get("raceName", "")} for r in rounds],
        "drivers": finish(drivers),
        "teams": finish(teams),
    }
