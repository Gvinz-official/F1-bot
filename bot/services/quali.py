"""Итоги квалификации: отставания, блок «Главное» и текст сообщения."""
import html

from bot.i18n import t

# Цвет команды -> эмодзи-плашка (кастомные эмодзи боты использовать не могут)
TEAM_BADGES = {
    "red_bull": "🔵", "ferrari": "🔴", "mercedes": "⚫", "mclaren": "🟠",
    "aston_martin": "🟢", "alpine": "🔷", "williams": "💙", "rb": "🟦",
    "racing_bulls": "🟦", "haas": "⚪", "sauber": "🟩", "audi": "⬛", "cadillac": "⬜",
}

GP_RU = {
    "Australian Grand Prix": "Гран-при Австралии", "Chinese Grand Prix": "Гран-при Китая",
    "Japanese Grand Prix": "Гран-при Японии", "Bahrain Grand Prix": "Гран-при Бахрейна",
    "Saudi Arabian Grand Prix": "Гран-при Саудовской Аравии", "Miami Grand Prix": "Гран-при Майами",
    "Canadian Grand Prix": "Гран-при Канады", "Monaco Grand Prix": "Гран-при Монако",
    "Spanish Grand Prix": "Гран-при Испании", "Barcelona-Catalunya Grand Prix": "Гран-при Барселоны",
    "Austrian Grand Prix": "Гран-при Австрии", "British Grand Prix": "Гран-при Великобритании",
    "Belgian Grand Prix": "Гран-при Бельгии", "Hungarian Grand Prix": "Гран-при Венгрии",
    "Dutch Grand Prix": "Гран-при Нидерландов", "Italian Grand Prix": "Гран-при Италии",
    "Azerbaijan Grand Prix": "Гран-при Азербайджана", "Singapore Grand Prix": "Гран-при Сингапура",
    "United States Grand Prix": "Гран-при США", "Mexico City Grand Prix": "Гран-при Мехико",
    "São Paulo Grand Prix": "Гран-при Сан-Паулу", "Las Vegas Grand Prix": "Гран-при Лас-Вегаса",
    "Qatar Grand Prix": "Гран-при Катара", "Abu Dhabi Grand Prix": "Гран-при Абу-Даби",
}


GP_UZ = {
    "Australian Grand Prix": "Avstraliya Gran-prisi", "Chinese Grand Prix": "Xitoy Gran-prisi",
    "Japanese Grand Prix": "Yaponiya Gran-prisi", "Bahrain Grand Prix": "Bahrayn Gran-prisi",
    "Saudi Arabian Grand Prix": "Saudiya Arabistoni Gran-prisi", "Miami Grand Prix": "Mayami Gran-prisi",
    "Canadian Grand Prix": "Kanada Gran-prisi", "Monaco Grand Prix": "Monako Gran-prisi",
    "Spanish Grand Prix": "Ispaniya Gran-prisi", "Barcelona-Catalunya Grand Prix": "Barselona Gran-prisi",
    "Austrian Grand Prix": "Avstriya Gran-prisi", "British Grand Prix": "Buyuk Britaniya Gran-prisi",
    "Belgian Grand Prix": "Belgiya Gran-prisi", "Hungarian Grand Prix": "Vengriya Gran-prisi",
    "Dutch Grand Prix": "Niderlandiya Gran-prisi", "Italian Grand Prix": "Italiya Gran-prisi",
    "Azerbaijan Grand Prix": "Ozarbayjon Gran-prisi", "Singapore Grand Prix": "Singapur Gran-prisi",
    "United States Grand Prix": "AQSh Gran-prisi", "Mexico City Grand Prix": "Mexiko Gran-prisi",
    "São Paulo Grand Prix": "San-Paulu Gran-prisi", "Las Vegas Grand Prix": "Las-Vegas Gran-prisi",
    "Qatar Grand Prix": "Qatar Gran-prisi", "Abu Dhabi Grand Prix": "Abu-Dabi Gran-prisi",
}


def badge(team_id):
    return TEAM_BADGES.get(team_id, "▫️")


def parse_time(value):
    """'1:21.695' -> 81.695; пустое или битое значение -> None."""
    if not value or not isinstance(value, str):
        return None
    try:
        if ":" in value:
            minutes, seconds = value.split(":", 1)
            return int(minutes) * 60 + float(seconds)
        return float(value)
    except ValueError:
        return None


def has_times(results):
    """True, если источник уже отдал хоть какие-то времена (Q1/Q2/Q3)."""
    return any(r.get("Q1") or r.get("Q2") or r.get("Q3") for r in results)


def fmt_seconds(sec):
    """81.695 -> '1:21.695'."""
    minutes, rest = divmod(round(sec * 1000), 60000)
    return f"{minutes}:{rest / 1000:06.3f}" if minutes else f"{rest / 1000:.3f}"


def fill_times(results, times):
    """Копия итогов Jolpica с временами Q1/Q2/Q3 из запасного источника.
    Порядок финиша не трогаем, подставляем времена только там, где их нет."""
    out = []
    for r in results:
        r = dict(r)
        if not (r.get("Q1") or r.get("Q2") or r.get("Q3")):
            number = r.get("number") or r["Driver"].get("permanentNumber")
            try:
                found = times.get(int(number))
            except (TypeError, ValueError):
                found = None
            if found:
                for key, value in zip(("Q1", "Q2", "Q3"), found):
                    r[key] = fmt_seconds(value) if value else ""
        out.append(r)
    return out


def _sorted(results):
    rows = [r for r in results if str(r.get("position", "")).isdigit()]
    return sorted(rows, key=lambda r: int(r["position"]))


def build_rows(results):
    """Как в протоколе: поул и места ниже Q3 показываем временем сегмента,
    остальных из Q3 — отставанием от поула."""
    rows, pole_time = [], None
    for r in _sorted(results):
        q1, q2, q3 = r.get("Q1") or "", r.get("Q2") or "", r.get("Q3") or ""
        if q3 and pole_time is None:
            pole_time, text, kind = parse_time(q3), q3, "time"
        elif q3 and pole_time is not None and parse_time(q3) is not None:
            text, kind = f"+{parse_time(q3) - pole_time:.3f}", "gap"
        else:
            text, kind = q3 or q2 or q1 or "", "time"
        d, c = r["Driver"], r["Constructor"]
        rows.append({
            "id": d["driverId"], "pos": int(r["position"]), "code": d.get("code") or d["familyName"][:3].upper(),
            "name": f'{d["givenName"]} {d["familyName"]}', "family": d["familyName"],
            "team": c["name"], "team_id": c["constructorId"], "text": text, "kind": kind,
            "seg": "Q3" if q3 else ("Q2" if q2 else "Q1"),
        })
    return rows


def summary(results):
    """{'pole': ..., 'p2': ..., 'gap': 0.128} или None, если нет двух времён Q3."""
    top = [r for r in _sorted(results) if parse_time(r.get("Q3"))][:2]
    if len(top) < 2:
        return None
    return {
        "pole": top[0]["Driver"]["familyName"], "p2": top[1]["Driver"]["familyName"],
        "gap": round(parse_time(top[1]["Q3"]) - parse_time(top[0]["Q3"]), 3),
    }


def race_title(lang, name):
    table = {"ru": GP_RU, "uz": GP_UZ}.get(lang)
    return table.get(name, name) if table else name


def summary_text(lang, s):
    key = "quali_close" if s["gap"] < 0.3 else "quali_far"
    return t(lang, key, pole=html.escape(s["pole"]), p2=html.escape(s["p2"]), gap=f'{s["gap"]:.3f}')


def summary_plain(lang, s):
    """Фраза «Главное» без HTML-экранирования (для картинки)."""
    key = "quali_close" if s["gap"] < 0.3 else "quali_far"
    return t(lang, key, pole=s["pole"], p2=s["p2"], gap=f'{s["gap"]:.3f}')


def caption(lang, race_name, results):
    """Короткая подпись под картинкой (лимит Telegram: 1024 символа)."""
    out = t(lang, "quali_title", race=html.escape(race_title(lang, race_name)))
    s = summary(results)
    if s:
        out += "\n\n💜 " + summary_text(lang, s)
    elif not has_times(results):
        out += "\n\n" + t(lang, "quali_no_times")
    return out


def build_text(lang, race_name, results):
    lines = [t(lang, "quali_title", race=html.escape(race_title(lang, race_name))), "",
             f'<b>{t(lang, "quali_protocol")}</b>']
    for r in build_rows(results):
        tail = f' · {r["text"]}' if r["text"] else ""
        lines.append(f'<code>{r["pos"]:02d}</code> {badge(r["team_id"])} <b>{html.escape(r["family"])}</b>{tail}')
    if not has_times(results):
        lines += ["", t(lang, "quali_no_times")]
    s = summary(results)
    if s:
        lines += ["", f'<b>{t(lang, "quali_main")}</b>', "💜 " + summary_text(lang, s)]
    return "\n".join(lines)
