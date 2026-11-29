"""Запасной источник: OpenF1 (бесплатные исторические данные, без ключа).

Используется только для времён квалификации, когда Jolpica отдал порядок финиша,
а времена Q1/Q2/Q3 ещё нет. Любая ошибка здесь не должна ломать бота.
"""
import time
from datetime import datetime, timedelta, timezone

import httpx

BASE = "https://api.openf1.org/v1"
SESSIONS_TTL = 3600
MATCH_WINDOW = timedelta(hours=12)


def _parse_iso(value):
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class OpenF1Client:
    def __init__(self, transport=None):
        self._client = httpx.AsyncClient(base_url=BASE, timeout=10, transport=transport)
        self._sessions = {}  # год -> (когда истекает, список сессий)

    async def close(self):
        await self._client.aclose()

    async def _get_list(self, path, params):
        r = await self._client.get(path, params=params)
        if r.status_code == 404:  # результаты ещё не опубликованы
            return []
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []

    async def _qualifying_sessions(self, year):
        hit = self._sessions.get(year)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        sessions = await self._get_list("/sessions", {"year": year, "session_name": "Qualifying"})
        self._sessions[year] = (time.monotonic() + SESSIONS_TTL, sessions)
        return sessions

    async def qualifying_times(self, year, quali_dt):
        """{номер пилота: [Q1, Q2, Q3 в секундах или None]} либо None, если данных нет."""
        best, best_gap = None, MATCH_WINDOW
        for s in await self._qualifying_sessions(year):
            start = _parse_iso(s.get("date_start"))
            if start and abs(start - quali_dt) <= best_gap and s.get("session_key") is not None:
                best, best_gap = s["session_key"], abs(start - quali_dt)
        if best is None:
            return None
        out = {}
        for row in await self._get_list("/session_result", {"session_key": best}):
            number, durations = row.get("driver_number"), row.get("duration")
            if not isinstance(number, int) or not isinstance(durations, list):
                continue
            times = [d if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else None
                     for d in durations[:3]]
            times += [None] * (3 - len(times))
            if any(times):
                out[number] = times
        return out or None
