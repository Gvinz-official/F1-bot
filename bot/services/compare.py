"""Сравнение двух пилотов: чистые функции, данные приходят из зачёта и статистики."""

# (ключ, где лежит значение, чем лучше: "high" — больше, "low" — меньше)
METRICS = (
    ("pos", "standing", "low"),
    ("points", "standing", "high"),
    ("wins", "standing", "high"),
    ("podiums", "season", "high"),
    ("poles", "season", "high"),
    ("titles", "career", "high"),
    ("career_wins", "career", "high"),
    ("career_points", "career", "high"),
    ("seasons", "career", "high"),
)


def _value(key, standing, season, career):
    if key == "pos":
        return standing.get("pos")
    if key == "points":
        return standing.get("points")
    if key == "wins":
        return standing.get("wins")
    if key in ("podiums", "poles"):
        return (season or {}).get(key)
    src = {"titles": "titles", "career_wins": "wins", "career_points": "points", "seasons": "seasons"}[key]
    return (career or {}).get(src)


def _better(a, b, mode):
    if a is None or b is None or a == b:
        return None
    return "a" if (a > b if mode == "high" else a < b) else "b"


def build_compare(a, b):
    """a, b: {"standing": {...}, "season": {...}|None, "career": {...}|None} -> список строк сравнения."""
    rows = []
    for key, _, mode in METRICS:
        va = _value(key, a["standing"], a.get("season"), a.get("career"))
        vb = _value(key, b["standing"], b.get("season"), b.get("career"))
        if va is None and vb is None:
            continue
        rows.append({"key": key, "a": va, "b": vb, "better": _better(va, vb, mode)})
    return rows


def points_head_to_head(progress, a_id, b_id):
    """В скольких гонках сезона пилот набрал больше очков, чем соперник (по накопленным очкам графика).
    -> {"a": n, "b": m, "tie": k, "rounds": r} или None, если данных нет."""
    series = {s["id"]: s["pts"] for s in progress.get("drivers", [])}
    pa, pb = series.get(a_id), series.get(b_id)
    if not pa or not pb:
        return None
    n = min(len(pa), len(pb))
    wins = {"a": 0, "b": 0, "tie": 0}
    prev_a = prev_b = 0
    for i in range(n):
        da, db = pa[i] - prev_a, pb[i] - prev_b
        prev_a, prev_b = pa[i], pb[i]
        wins["a" if da > db else "b" if db > da else "tie"] += 1
    return {**wins, "rounds": n}
