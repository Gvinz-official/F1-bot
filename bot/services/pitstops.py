"""Пит-стопы гонки: сводка из ответа Jolpica (/{season}/{round}/pitstops)."""


def parse_duration(text):
    """'21.862' или '1:02.345' -> секунды (float) или None."""
    try:
        text = str(text).strip()
        if ":" in text:
            m, s = text.split(":", 1)
            return int(m) * 60 + float(s)
        return float(text)
    except (TypeError, ValueError):
        return None


def summarize(stops, names, top=5):
    """stops: список из Jolpica; names: {driverId: имя}. Секунды стопа дольше минуты не считаем рекордными:
    это обычно стоянка при красном флаге."""
    clean = []
    for s in stops or []:
        sec = parse_duration(s.get("duration"))
        driver = s.get("driverId")
        if sec is None or not driver:
            continue
        try:
            lap = int(s.get("lap"))
        except (TypeError, ValueError):
            lap = None
        clean.append({"id": driver, "lap": lap, "sec": sec})
    quick = sorted((c for c in clean if c["sec"] < 60), key=lambda c: c["sec"])
    per = {}
    for c in clean:
        d = per.setdefault(c["id"], {"id": c["id"], "stops": 0, "best": None})
        d["stops"] += 1
        if c["sec"] < 60 and (d["best"] is None or c["sec"] < d["best"]):
            d["best"] = c["sec"]
    name = lambda i: names.get(i) or i.replace("_", " ").title()  # noqa: E731
    return {
        "total": len(clean),
        "fastest": [{"id": q["id"], "name": name(q["id"]), "lap": q["lap"], "sec": round(q["sec"], 3)} for q in quick[:top]],
        "drivers": [
            {"id": d["id"], "name": name(d["id"]), "stops": d["stops"],
             "best": round(d["best"], 3) if d["best"] is not None else None}
            for d in sorted(per.values(), key=lambda d: (-d["stops"], d["best"] if d["best"] is not None else 99))
        ],
    }
