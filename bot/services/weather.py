"""Прогноз погоды на уик-энд Гран-при: Open-Meteo (бесплатно, без ключа).

Прогноз доступен не дальше чем на 16 дней вперёд, поэтому для далёких этапов
возвращаем статус too_early и дату, с которой он появится.
Ошибки источника не должны ломать экран: вызывающий код показывает пустое состояние.
"""
import time
from datetime import date, datetime, timedelta, timezone

BASE = "https://api.open-meteo.com/v1/forecast"
HORIZON_DAYS = 15
TTL = 1800

# Коды WMO -> короткие категории; подписи рисует приложение
KINDS = (
    (0, "clear"), (1, "clear"), (2, "partly"), (3, "cloudy"), (45, "fog"), (48, "fog"),
    (51, "drizzle"), (53, "drizzle"), (55, "drizzle"), (56, "drizzle"), (57, "drizzle"),
    (61, "rain"), (63, "rain"), (65, "rain"), (66, "rain"), (67, "rain"),
    (71, "snow"), (73, "snow"), (75, "snow"), (77, "snow"), (85, "snow"), (86, "snow"),
    (80, "rain"), (81, "rain"), (82, "rain"), (95, "storm"), (96, "storm"), (97, "storm"), (99, "storm"),
)
_KIND = dict(KINDS)


def kind_for(code):
    try:
        return _KIND.get(int(code), "cloudy")
    except (TypeError, ValueError):
        return "cloudy"


def _num(value, digits=0):
    try:
        return round(float(value), digits) if digits else int(round(float(value)))
    except (TypeError, ValueError):
        return None


def parse_daily(data):
    """Ответ Open-Meteo -> список дней. Пропуски в данных остаются None."""
    daily = (data or {}).get("daily") or {}
    days = daily.get("time") or []

    def col(name, i):
        arr = daily.get(name) or []
        return arr[i] if i < len(arr) else None

    out = []
    for i, day in enumerate(days):
        out.append({
            "date": day,
            "tmax": _num(col("temperature_2m_max", i)),
            "tmin": _num(col("temperature_2m_min", i)),
            "rain": _num(col("precipitation_probability_max", i)),
            "wind": _num(col("wind_speed_10m_max", i)),
            "kind": kind_for(col("weather_code", i)),
        })
    return out


def window(race_dates, today):
    """Какие даты уик-энда можно запросить. -> (start, end, status), status: ok | too_early | past"""
    first, last = min(race_dates), max(race_dates)
    if last < today:
        return None, None, "past"
    start = max(first, today)
    limit = today + timedelta(days=HORIZON_DAYS)
    if start > limit:
        return None, None, "too_early"
    return start, min(last, limit), "ok"


async def _http_json(params):
    import httpx  # внутри функции: модуль погоды работает и в окружении без httpx (тесты)

    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(BASE, params=params)
        r.raise_for_status()
        return r.json()


class WeatherClient:
    def __init__(self, get_json=None):
        self._get_json = get_json or _http_json
        self._cache = {}

    async def close(self):
        return None

    async def fetch(self, lat, lon, start, end):
        key = (round(lat, 3), round(lon, 3), start, end)
        hit = self._cache.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        data = await self._get_json({
            "latitude": lat, "longitude": lon, "timezone": "auto",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max,weather_code",
            "start_date": start.isoformat(), "end_date": end.isoformat(),
        })
        days = parse_daily(data)
        self._cache[key] = (time.monotonic() + TTL, days)
        return days

    async def weekend(self, race, today=None):
        """Прогноз на дни уик-энда. -> {status, days, race_date, available_from}"""
        today = today or datetime.now(timezone.utc).date()
        loc = race["Circuit"]["Location"]
        lat, lon = float(loc["lat"]), float(loc["long"])
        race_day = date.fromisoformat(race["date"])
        dates = [race_day]
        for key in ("FirstPractice", "SecondPractice", "ThirdPractice", "Qualifying", "Sprint", "SprintQualifying", "SprintShootout"):
            if race.get(key, {}).get("date"):
                dates.append(date.fromisoformat(race[key]["date"]))
        start, end, status = window(dates, today)
        out = {"status": status, "race_date": race["date"], "days": [],
               "available_from": (min(dates) - timedelta(days=HORIZON_DAYS)).isoformat()}
        if status == "ok":
            out["days"] = await self.fetch(lat, lon, start, end)
        return out
