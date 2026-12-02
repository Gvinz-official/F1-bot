import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx

from bot.config import (
    BASE,
    CACHE_TTL_DAY,
    CACHE_TTL_LONG,
    CACHE_TTL_SHORT,
    HTTP_RETRIES,
    HTTP_TIMEOUT,
)
from bot.services import progress, quali, sessionmsg
from bot.services.openf1 import OpenF1Client
from bot.utils.cache import cached
from bot.utils.dates import parse_dt, race_sessions

log = logging.getLogger(__name__)


def _to_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class F1Client:
    def __init__(self, openf1=None):
        self._client = httpx.AsyncClient(base_url=BASE, timeout=HTTP_TIMEOUT)
        self._openf1 = openf1 or OpenF1Client()

    async def close(self):
        await self._client.aclose()
        await self._openf1.close()

    async def _get(self, path):
        for attempt in range(HTTP_RETRIES):
            is_last = attempt == HTTP_RETRIES - 1
            try:
                r = await self._client.get(path)
            except httpx.TransportError:
                if is_last:
                    raise
            else:
                if r.status_code < 500 and r.status_code != 429:
                    r.raise_for_status()
                    return r.json()["MRData"]
                if is_last:
                    r.raise_for_status()
            await asyncio.sleep(2 ** attempt)

    # ---------- календарь ----------
    @cached(ttl=CACHE_TTL_LONG)
    async def get_schedule(self):
        data = await self._get("/current.json?limit=40")
        return data["RaceTable"]["Races"]

    async def get_next_race(self):
        """Ближайшая гонка по расписанию (гонка считается идущей ещё 3 часа)."""
        now = datetime.now(timezone.utc)
        for race in await self.get_schedule():
            dt = parse_dt(race)
            if dt is None:
                if race.get("date", "") >= now.date().isoformat():
                    return race
            elif dt + timedelta(hours=3) > now:
                return race
        return None

    # ---------- результаты ----------
    @cached(ttl=CACHE_TTL_SHORT)
    async def get_last_results(self):
        data = await self._get("/current/last/results.json")
        races = data["RaceTable"]["Races"]
        if not races:
            return None
        return races[0]

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_race_results(self, season, rnd):
        data = await self._get(f"/{season}/{rnd}/results.json")
        races = data["RaceTable"]["Races"]
        return races[0] if races else None

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_qualifying_race(self, season, rnd):
        """Гонка с итогами квалификации (Q1/Q2/Q3) или None, если их ещё нет."""
        data = await self._get(f"/{season}/{rnd}/qualifying.json")
        races = data["RaceTable"]["Races"]
        race = races[0] if races and races[0].get("QualifyingResults") else None
        if race and not quali.has_times(race["QualifyingResults"]):
            race = await self._with_backup_times(race, season, rnd)
        return race

    async def _with_backup_times(self, race, season, rnd):
        """Jolpica иногда отдаёт только порядок финиша: времена берём из OpenF1."""
        try:
            sched = next((r for r in await self.get_schedule()
                          if str(r["season"]) == str(season) and int(r["round"]) == int(rnd)), None)
            q_dt = parse_dt(sched.get("Qualifying")) if sched else None
            if q_dt is None:
                return race
            times = await self._openf1.qualifying_times(int(season), q_dt)
            if times:
                race = dict(race, QualifyingResults=quali.fill_times(race["QualifyingResults"], times))
        except Exception as e:  # запасной источник не должен ломать основной
            log.warning("OpenF1 недоступен: %s", e)
        return race

    async def get_qualifying(self, season, rnd):
        race = await self.get_qualifying_race(season, rnd)
        return race["QualifyingResults"] if race else []

    async def get_latest_qualifying(self):
        """Квалификация текущего уикенда, а если её ещё нет, то последней гонки."""
        nxt = await self.get_next_race()
        if nxt:
            race = await self.get_qualifying_race(nxt["season"], nxt["round"])
            if race:
                return race
        last = await self.get_last_results()
        if last:
            return await self.get_qualifying_race(last["season"], last["round"])
        return None

    @cached(ttl=CACHE_TTL_LONG)
    async def get_season_rounds(self, season):
        data = await self._get(f"/{season}.json?limit=40")
        return data["RaceTable"]["Races"]

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_results_any(self, season, rnd):
        """Итоги гонки любого сезона (limit с запасом для старых лет)."""
        data = await self._get(f"/{season}/{rnd}/results.json?limit=100")
        races = data["RaceTable"]["Races"]
        return races[0] if races else None

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_sprint_results(self, season, rnd):
        data = await self._get(f"/{season}/{rnd}/sprint.json?limit=100")
        races = data["RaceTable"]["Races"]
        return races[0] if races and races[0].get("SprintResults") else None

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_practice_rows(self, season, rnd, key):
        """Итоги практики. Jolpica их не публикует, поэтому берём из OpenF1, а имена, флаги и команды из зачёта
        (пилоты сопоставляются по номеру). None, если данных ещё нет или источник недоступен."""
        names = {"fp1": "Practice 1", "fp2": "Practice 2", "fp3": "Practice 3"}
        try:
            sched = next((r for r in await self.get_schedule()
                          if str(r["season"]) == str(season) and int(r["round"]) == int(rnd)), None)
            start = dict(race_sessions(sched)).get(key) if sched else None
            if start is None or key not in names:
                return None
            rows = await self._openf1.session_rows(int(season), names[key], start)
            if not rows:
                return None
            by_number = {}
            for r in await self.get_standings():
                d, c = r["Driver"], (r.get("Constructors") or [{}])[-1]
                number = str(d.get("permanentNumber") or "")
                if number.isdigit():
                    by_number[int(number)] = {
                        "id": d["driverId"], "given": d["givenName"], "family": d["familyName"],
                        "nat": d.get("nationality", ""), "team_id": c.get("constructorId", ""), "team": c.get("name", ""),
                    }
            return sessionmsg.rows_from_practice(rows, by_number) or None
        except Exception as e:  # практика не должна ломать остальное
            log.warning("Итоги практики недоступны: %s", e)
            return None

    # ---------- OpenF1: живые данные и фото ----------
    @cached(ttl=5)
    async def get_live(self):
        return await self._openf1.live_snapshot()

    async def get_photos(self):
        return await self._openf1.photos()

    # ---------- зачёты ----------
    @cached(ttl=CACHE_TTL_SHORT)
    async def get_standings(self):
        data = await self._get("/current/driverStandings.json")
        lists = data["StandingsTable"]["StandingsLists"]
        if not lists:
            return []
        self.standings_round = _to_int(lists[0].get("round"))  # после какого этапа посчитан зачёт
        return lists[0]["DriverStandings"]

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_constructor_standings(self):
        data = await self._get("/current/constructorStandings.json")
        lists = data["StandingsTable"]["StandingsLists"]
        if not lists:
            return []
        self.standings_round = _to_int(lists[0].get("round"))
        return lists[0]["ConstructorStandings"]

    @cached(ttl=CACHE_TTL_LONG)
    async def get_season_drivers(self):
        """Список пилотов сезона — запасной вариант, пока нет зачёта."""
        data = await self._get("/current/drivers.json?limit=60")
        return data["DriverTable"]["Drivers"]

    @cached(ttl=CACHE_TTL_SHORT)
    async def get_driver_season_stats(self, driver_id):
        """Подиумы и поулы пилота в текущем сезоне."""
        res = await self._get(f"/current/drivers/{driver_id}/results.json?limit=40")
        podiums = sum(
            1 for race in res["RaceTable"]["Races"] for r in race.get("Results", [])
            if str(r.get("position")) in ("1", "2", "3")
        )
        qual = await self._get(f"/current/drivers/{driver_id}/qualifying.json?limit=40")
        poles = sum(
            1 for race in qual["RaceTable"]["Races"] for q in race.get("QualifyingResults", [])
            if str(q.get("position")) == "1"
        )
        return {"podiums": podiums, "poles": poles}

    async def _paged_races(self, path, field):
        """Все этапы сезона из постраничного ответа: {номер этапа: гонка с объединёнными результатами}."""
        out, offset = {}, 0
        while offset < 5000:
            data = await self._get(f"{path}?limit=100&offset={offset}")
            races = data["RaceTable"]["Races"]
            for race in races:
                rnd = int(race["round"])
                if rnd in out:
                    out[rnd][field] = out[rnd][field] + race.get(field, [])
                else:
                    out[rnd] = dict(race, **{field: list(race.get(field, []))})
            offset += 100
            if not races or offset >= (_to_int(data.get("total"), 0) or 0):
                break
        return out

    @cached(ttl=CACHE_TTL_LONG // 2)
    async def get_points_progress(self):
        """Накопленные очки пилотов и команд по этапам (для графика)."""
        races = await self._paged_races("/current/results.json", "Results")
        try:
            sprints = await self._paged_races("/current/sprint.json", "SprintResults")
        except httpx.HTTPError:
            sprints = {}
        return progress.build_progress(races, sprints)

    # ---------- пит-стопы и трассы ----------
    @cached(ttl=CACHE_TTL_LONG)
    async def get_pitstops(self, season, rnd):
        """Все пит-стопы гонки (список из Jolpica) или [], если данных нет."""
        data = await self._get(f"/{season}/{rnd}/pitstops.json?limit=100")
        races = data["RaceTable"]["Races"]
        return races[0].get("PitStops", []) if races else []

    @cached(ttl=CACHE_TTL_DAY)
    async def get_circuit_winners(self, circuit_id, count=6):
        """Последние победители на трассе: [{season, race, driver_id, driver, team}], новые первыми."""
        total = _to_int((await self._get(f"/circuits/{circuit_id}/results/1.json?limit=1")).get("total"), 0)
        if not total:
            return []
        offset = max(total - count, 0)
        data = await self._get(f"/circuits/{circuit_id}/results/1.json?limit={count}&offset={offset}")
        out = []
        for race in data["RaceTable"]["Races"]:
            res = (race.get("Results") or [{}])[0]
            drv = res.get("Driver") or {}
            out.append({
                "season": race.get("season"), "race": race.get("raceName"),
                "driver_id": drv.get("driverId"),
                "driver": f"{drv.get('givenName', '')} {drv.get('familyName', '')}".strip(),
                "team": (res.get("Constructor") or {}).get("name", ""),
            })
        return list(reversed(out))

    # ---------- карьера ----------
    @cached(ttl=CACHE_TTL_DAY)
    async def get_driver_career(self, driver_id):
        data = await self._get(f"/drivers/{driver_id}/driverStandings.json?limit=100")
        history = []
        for sl in data["StandingsTable"]["StandingsLists"]:
            rows = sl.get("DriverStandings") or []
            if not rows:
                continue
            row = rows[0]
            teams = row.get("Constructors") or [{}]
            history.append({
                "season": sl["season"],
                "pos": _to_int(row.get("position")),
                "points": float(row.get("points", 0)),
                "wins": _to_int(row.get("wins"), 0),
                "team": teams[-1].get("name", ""),
            })
        return _summarize(history)

    @cached(ttl=CACHE_TTL_DAY)
    async def get_constructor_career(self, constructor_id):
        data = await self._get(
            f"/constructors/{constructor_id}/constructorStandings.json?limit=100"
        )
        history = []
        for sl in data["StandingsTable"]["StandingsLists"]:
            rows = sl.get("ConstructorStandings") or []
            if not rows:
                continue
            row = rows[0]
            history.append({
                "season": sl["season"],
                "pos": _to_int(row.get("position")),
                "points": float(row.get("points", 0)),
                "wins": _to_int(row.get("wins"), 0),
                "team": row.get("Constructor", {}).get("name", ""),
            })
        return _summarize(history)


_TOTALS = {}  # driver_id -> (когда истекает, итоги); ошибки не кэшируем


async def _total(client, path):
    data = await client._get(path)
    return _to_int(data.get("total"))


async def _driver_totals(self, driver_id):
    """Подиумы и поулы пилота за карьеру: берём поле total из ответов Jolpica (limit=1)."""
    hit = _TOTALS.get(driver_id)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    out = {"podiums": None, "poles": None}
    try:
        counts = [await _total(self, f"/drivers/{driver_id}/results/{p}.json?limit=1") for p in (1, 2, 3)]
        if None not in counts:
            out["podiums"] = sum(counts)
    except httpx.HTTPError as e:
        log.warning("подиумы %s: %s", driver_id, e)
    try:
        out["poles"] = await _total(self, f"/drivers/{driver_id}/qualifying/1.json?limit=1")
    except httpx.HTTPError as e:
        log.warning("поулы %s: %s", driver_id, e)
    if None not in out.values():
        _TOTALS[driver_id] = (time.monotonic() + CACHE_TTL_DAY, out)
    return out


F1Client.get_driver_totals = _driver_totals


def _summarize(history):
    history.sort(key=lambda h: h["season"])
    positions = [h["pos"] for h in history if h["pos"]]
    return {
        "seasons": len(history),
        "titles": sum(1 for h in history if h["pos"] == 1),
        "wins": sum(h["wins"] for h in history),
        "points": sum(h["points"] for h in history),
        "best": min(positions) if positions else None,
        "first": history[0]["season"] if history else None,
        "history": list(reversed(history[-8:])),
    }


if __name__ == "__main__":

    async def check():
        f1 = F1Client()
        race = await f1.get_next_race()
        print(race["raceName"] if race else "нет гонок")
        last = await f1.get_last_results()
        print(last["raceName"] if last else "нет результатов")
        standings = await f1.get_standings()
        print(len(standings), "пилотов в зачёте")
        constructors = await f1.get_constructor_standings()
        print(len(constructors), "команд в кубке")
        t = time.monotonic()
        await f1.close()

    asyncio.run(check())
