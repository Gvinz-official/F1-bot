"""Борьба за титул: кто ещё математически может стать чемпионом."""

# максимум очков за этап и за спринт: (пилот, команда)
POINTS = {"drivers": (25, 8), "teams": (43, 15)}


def title_fight(rows, races_left, sprints_left, kind="drivers"):
    """rows: строки зачёта (нужны id, name, points). Возвращает сводку и таблицу.

    Пилот «в борьбе», если даже при нуле у лидера он может его догнать:
    очки сейчас + все очки, которые ещё можно набрать, не меньше очков лидера.
    """
    per_race, per_sprint = POINTS[kind]
    available = races_left * per_race + sprints_left * per_sprint
    ranked = sorted(rows, key=lambda r: (-r["points"], r.get("pos") or 999))
    if not ranked:
        return {"remaining": {"races": races_left, "sprints": sprints_left, "points": available},
                "leader": None, "lead": 0, "clinched": False, "rows": []}
    leader = ranked[0]
    out = []
    for r in ranked:
        possible = r["points"] + available
        item = {k: r[k] for k in ("id", "code", "name", "team", "team_id", "number") if k in r}
        item.update({"points": r["points"], "gap": leader["points"] - r["points"],
                     "max_possible": possible, "alive": possible >= leader["points"]})
        out.append(item)
    runner_up = ranked[1] if len(ranked) > 1 else None
    clinched = runner_up is None or leader["points"] > runner_up["points"] + available
    return {
        "remaining": {"races": races_left, "sprints": sprints_left, "points": available},
        "leader": leader["id"],
        "lead": leader["points"] - runner_up["points"] if runner_up else 0,
        "clinched": clinched,
        "rows": out,
    }
