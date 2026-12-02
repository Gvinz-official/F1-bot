"""Календарь сезона в формате iCalendar (.ics): подписка в Google и Apple Календаре."""
from datetime import datetime, timedelta, timezone

from bot.i18n import t
from bot.services.quali import race_title
from bot.utils.dates import race_sessions

DURATION = {"fp1": 60, "fp2": 60, "fp3": 60, "sprint_quali": 45, "sprint": 60, "quali": 60, "race": 120}


def _esc(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r", "").replace("\n", "\\n"))


def _fold(line):
    """Строки .ics не длиннее 75 байт: переносим, не разрывая многобайтные символы."""
    if len(line.encode("utf-8")) <= 75:
        return line
    parts, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 75:
            parts.append(cur)
            cur, size = " " + ch, 1 + n  # строка-продолжение начинается с пробела
        else:
            cur += ch
            size += n
    parts.append(cur)
    return "\r\n".join(parts)


def _stamp(dt):
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_ics(races, lang="en", alarm=30):
    """alarm: за сколько минут напомнить (0 — без напоминания)."""
    season = races[0]["season"] if races else ""
    stamp = _stamp(datetime(int(season) if str(season).isdigit() else 2026, 1, 1, tzinfo=timezone.utc))
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//F1 Tracker//Calendar//EN", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH", f"X-WR-CALNAME:F1 {season}", "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H",
    ]
    for race in races:
        circuit, loc = race["Circuit"], race["Circuit"]["Location"]
        title = race_title(lang, race["raceName"])
        where = f'{circuit["circuitName"]}, {loc["locality"]}, {loc["country"]}'
        for key, start in race_sessions(race):
            session = t(lang, "session_" + key)
            summary = f"{title} — {session}"
            lines += [
                "BEGIN:VEVENT", f'UID:{race["season"]}-{race["round"]}-{key}@f1tracker', f"DTSTAMP:{stamp}",
                f"DTSTART:{_stamp(start)}", f"DTEND:{_stamp(start + timedelta(minutes=DURATION.get(key, 60)))}",
                f"SUMMARY:{_esc(summary)}", f"LOCATION:{_esc(where)}",
                f'DESCRIPTION:{_esc(t(lang, "ics_round", n=race["round"]))}',
            ]
            if alarm:
                lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f'DESCRIPTION:{_esc(t(lang, "ics_soon", session=session, m=alarm))}',
                          f"TRIGGER:-PT{int(alarm)}M", "END:VALARM"]
            lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
