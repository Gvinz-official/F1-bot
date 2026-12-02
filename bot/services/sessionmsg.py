"""Итоги сессий (практики, квалификация, спринт, гонка): строки таблицы и текст сообщения.

Формат: заголовок, строка лидера, затем все пилоты: флаг, цвет команды, фамилия, время.
Сообщение отправляется только когда времена есть в источнике (см. has_times).
"""
import html

from bot.i18n import t
from bot.services import names, quali

LEAD_LABEL = {"quali": "res_pole", "race": "res_winner", "sprint": "res_winner"}
TIMED_KINDS = ("fp1", "fp2", "fp3", "quali")


def _mk(pos, driver, team_id, team, text, gap, timed):
    return {
        "pos": pos, "id": driver.get("driverId", ""), "given": driver.get("givenName", ""),
        "family": driver.get("familyName", ""), "nat": driver.get("nationality", ""),
        "team_id": team_id, "team": team, "text": text, "gap": gap, "timed": timed,
    }


def rows_from_quali(results):
    rows, pole = [], None
    for r in quali._sorted(results):
        d, c = r["Driver"], r["Constructor"]
        q3, q2, q1 = r.get("Q3") or "", r.get("Q2") or "", r.get("Q1") or ""
        text, gap = q3 or q2 or q1, ""
        if q3:  # отставание считаем только среди попавших в Q3: их время сравнимо
            secs = quali.parse_time(q3)
            if pole is None:
                pole = secs
            elif secs is not None and pole is not None:
                gap = f"+{secs - pole:.3f}"
        rows.append(_mk(int(r["position"]), d, c["constructorId"], c["name"], text, gap, bool(text)))
    return rows


def rows_from_race(results):
    """Гонка или спринт (Results / SprintResults из ответа Jolpica)."""
    rows = []
    for r in results:
        pos = str(r.get("position", ""))
        if not pos.isdigit():
            continue
        d, c = r["Driver"], r["Constructor"]
        finish = (r.get("Time") or {}).get("time")
        rows.append(_mk(int(pos), d, c["constructorId"], c["name"], finish or str(r.get("status", "")), "", bool(finish)))
    return sorted(rows, key=lambda row: row["pos"])


def rows_from_practice(openf1_rows, by_number):
    """openf1_rows: session_result из OpenF1; by_number: {номер: строка зачёта}. Порядок по лучшему кругу."""
    timed = [
        r for r in openf1_rows
        if isinstance(r.get("driver_number"), int) and isinstance(r.get("duration"), (int, float))
        and not isinstance(r.get("duration"), bool) and r["duration"] > 0
    ]
    timed.sort(key=lambda r: r["duration"])
    best = timed[0]["duration"] if timed else None
    rows = []
    for i, r in enumerate(timed, 1):
        info = by_number.get(r["driver_number"]) or {}
        rows.append({
            "pos": i, "id": info.get("id", ""), "given": info.get("given", ""),
            "family": info.get("family") or f'#{r["driver_number"]}', "nat": info.get("nat", ""),
            "team_id": info.get("team_id", ""), "team": info.get("team", ""),
            "text": quali.fmt_seconds(r["duration"]), "gap": f"+{r['duration'] - best:.3f}" if i > 1 else "", "timed": True,
        })
    return rows


def has_times(rows):
    return any(r["timed"] for r in rows)


def _who(lang, r):
    return f'{names.flag(r["nat"])} {quali.badge(r["team_id"])}'


def format_message(lang, kind, race_name, rows):
    emoji = "⏱" if kind in TIMED_KINDS else "🏁"
    lines = [f'{emoji} <b>{t(lang, "session_" + kind)}</b> — {html.escape(quali.race_title(lang, race_name))}']
    if rows:
        lead = rows[0]
        team = f' ({html.escape(lead["team"])})' if lead["team"] else ""
        time = f' {html.escape(lead["text"])}' if lead["text"] else ""
        full = html.escape(names.full_name(lang, lead["given"], lead["family"]))
        lines.append(f'{t(lang, LEAD_LABEL.get(kind, "res_best_lap"))}: {_who(lang, lead)} <b>{full}</b>{team}{time}')
        lines.append("")
        for r in rows:
            tail = f' - {html.escape(r["text"])}' if r["text"] else ""
            gap = f' ({r["gap"]})' if r["gap"] else ""
            lines.append(f'{_who(lang, r)} {html.escape(names.short_name(lang, r["given"], r["family"]))}{tail}{gap}')
    if not has_times(rows):
        lines += ["", t(lang, "quali_no_times")]
    return "\n".join(lines)
