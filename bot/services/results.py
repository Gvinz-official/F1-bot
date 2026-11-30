"""Строки результатов гонки, спринта и квалификации для API мини-приложения.

Отсутствующие данные отдаём как None, а не как нули: интерфейс покажет прочерк.
"""
from bot.services.models import driver_info, num


def _int_or_none(value):
    s = str(value if value is not None else "")
    return int(s) if s.isdigit() else None


def finish_kind(row):
    """finished | dnf | dns | dsq по positionText и статусу из Ergast/Jolpica."""
    status = str(row.get("status") or "").lower()
    pos_text = str(row.get("positionText") or "").upper()
    if pos_text == "D" or "disqualified" in status:
        return "dsq"
    if "did not start" in status or "withdrew" in status or pos_text in ("W", "F", "N"):
        return "dns"
    if pos_text.isdigit() or (not pos_text and str(row.get("position", "")).isdigit()):
        return "finished"
    return "dnf"


def race_rows(results):
    out = []
    for r in results:
        d = driver_info(r["Driver"])
        grid = _int_or_none(r.get("grid"))
        d.update({
            "pos": _int_or_none(r.get("position")),
            "kind": finish_kind(r),
            "team": (r.get("Constructor") or {}).get("name", ""),
            "team_id": (r.get("Constructor") or {}).get("constructorId", ""),
            "grid": grid or None,  # 0 = старт из пит-лейн, отдельно не показываем
            "time": (r.get("Time") or {}).get("time") or "",
            "status": r.get("status", ""),
            "laps": _int_or_none(r.get("laps")),
            "points": num(r["points"]) if r.get("points") not in (None, "") else None,
        })
        out.append(d)
    return out


def quali_rows(results):
    rows = []
    for r in results:
        pos = _int_or_none(r.get("position"))
        if pos is None:
            continue
        d = driver_info(r["Driver"])
        d.update({
            "pos": pos,
            "team": (r.get("Constructor") or {}).get("name", ""),
            "team_id": (r.get("Constructor") or {}).get("constructorId", ""),
            "q1": r.get("Q1") or None,
            "q2": r.get("Q2") or None,
            "q3": r.get("Q3") or None,
        })
        rows.append(d)
    return sorted(rows, key=lambda x: x["pos"])
