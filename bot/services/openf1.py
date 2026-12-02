"""Запасной источник: OpenF1 (бесплатные исторические данные, без ключа).

Используется только для времён квалификации, когда Jolpica отдал порядок финиша,
а времена Q1/Q2/Q3 ещё нет. Любая ошибка здесь не должна ломать бота.
"""
import asyncio
import time
from datetime import datetime, timedelta, timezone

import httpx

from bot.config import OPENF1_TOKEN
from bot.services import live

BASE = "https://api.openf1.org/v1"
SESSIONS_TTL = 3600
PHOTOS_TTL = 6 * 3600
LIVE_SESSIONS_TTL = 60
MATCH_WINDOW = timedelta(hours=12)


def _parse_iso(value):
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class OpenF1Client:
    def __init__(self, transport=None):
        headers = {"Authorization": f"Bearer {OPENF1_TOKEN}"} if OPENF1_TOKEN else {}
        self._client = httpx.AsyncClient(base_url=BASE, timeout=10, transport=transport, headers=headers)
        self._sessions = {}  # год -> (когда истекает, список сессий)
        self._all_sessions = {}  # год -> (когда истекает, все сессии года)
        self._photos = (0.0, {})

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

    async def _sessions_named(self, year, name):
        key = (year, name)
        hit = self._all_sessions.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        sessions = await self._get_list("/sessions", {"year": year, "session_name": name})
        self._all_sessions[key] = (time.monotonic() + SESSIONS_TTL, sessions)
        return sessions

    async def session_rows(self, year, session_name, start_dt):
        """Строки session_result сессии (практика и др.), найденной по времени старта, либо None."""
        best, best_gap = None, MATCH_WINDOW
        for s in await self._sessions_named(year, session_name):
            start = _parse_iso(s.get("date_start"))
            if start and abs(start - start_dt) <= best_gap and s.get("session_key") is not None:
                best, best_gap = s["session_key"], abs(start - start_dt)
        if best is None:
            return None
        return await self._get_list("/session_result", {"session_key": best}) or None

    async def photos(self):
        """{код пилота: ссылка на фото}. Любая ошибка даёт пустой словарь."""
        exp, cached = self._photos
        if exp > time.monotonic():
            return cached
        rows = await self._get_list("/drivers", {"session_key": "latest"})
        out = {r["name_acronym"]: r["headshot_url"] for r in rows
               if r.get("name_acronym") and r.get("headshot_url")}
        self._photos = (time.monotonic() + PHOTOS_TTL, out)
        return out

    async def _year_sessions(self, year):
        hit = self._all_sessions.get(year)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        sessions = await self._get_list("/sessions", {"year": year})
        self._all_sessions[year] = (time.monotonic() + LIVE_SESSIONS_TTL, sessions)
        return sessions

    async def live_snapshot(self):
        """Снимок хронометража идущей или последней сессии. None, если сессий в этом году ещё не было."""
        now = datetime.now(timezone.utc)
        session = live.pick_session(await self._year_sessions(now.year), now)
        if session is None:
            return None
        key = {"session_key": session["session_key"]}
        parts = await asyncio.gather(
            self._get_list("/drivers", key),
            self._get_list("/position", key),
            self._get_list("/intervals", key),
            self._get_list("/laps", key),
            self._get_list("/stints", key),
            self._get_list("/race_control", key),
            return_exceptions=True,
        )
        # без списка пилотов и позиций таблицу не построить, остальное необязательно
        if isinstance(parts[0], Exception):
            raise parts[0]
        if isinstance(parts[1], Exception):
            raise parts[1]
        drivers, positions, *rest = [p if isinstance(p, list) else [] for p in parts]
        intervals, laps, stints, control = rest
        return live.build_snapshot(session, drivers, positions, intervals, laps, stints, control, now)
