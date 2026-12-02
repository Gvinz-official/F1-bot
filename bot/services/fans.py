"""Личные сообщения болельщикам: что произошло с их любимым пилотом."""
import html

from bot.i18n import t
from bot.services.models import num

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


def quali_note(lang, row):
    """row: строка из quali.build_rows."""
    name = html.escape(row["family"])
    if row["pos"] == 1:
        return t(lang, "fav_quali_pole", name=name, time=f' {row["text"]}' if row["text"] else "")
    if row["seg"] == "Q3" and row["text"]:
        detail = t(lang, "fav_q3_gap", gap=row["text"])
    elif row["seg"] == "Q2":
        detail = t(lang, "fav_out_q2")
    elif row["seg"] == "Q1" and row["text"]:
        detail = t(lang, "fav_out_q1")
    else:
        detail = ""
    return t(lang, "fav_quali", name=name, pos=row["pos"], detail=f" ({detail})" if detail else "")


def race_note(lang, result):
    """result: строка Results из ответа Jolpica."""
    name = html.escape(result["Driver"]["familyName"])
    status = str(result.get("status", "")).strip()
    finished = status == "Finished" or status.startswith("+")
    if not finished:
        return t(lang, "fav_dnf", name=name, status=html.escape(status or "—"))
    pos = int(result["position"]) if str(result.get("position", "")).isdigit() else None
    grid = int(result["grid"]) if str(result.get("grid", "")).isdigit() else None
    pts = num(result.get("points"))
    points = t(lang, "fav_pts", pts=f"{pts:g}") if pts else ""
    if pos == 1:
        return t(lang, "fav_win", name=name, points=points)
    if grid == 0:
        start = t(lang, "fav_start_pit")
    elif grid and pos:
        diff = grid - pos
        start = t(lang, "fav_start", grid=grid, delta=f", ▲{diff}" if diff > 0 else (f", ▼{-diff}" if diff < 0 else ""))
    else:
        start = ""
    return t(lang, "fav_race", medal=MEDALS.get(pos, "🏁"), name=name, pos=pos or "—", start=start, points=points)
