"""Фоновая задача: напоминания о сессиях, расчёт ставок, итоги гонки.

Отправку делает переданная функция send(user_id, text, lang) — так класс не зависит
от aiogram и легко тестируется.
"""
import asyncio
import html
import logging
from datetime import datetime, timedelta, timezone

from bot import config
from bot.config import DEFAULT_TIMEZONE
from bot.i18n import t
from bot.services import fans, ics, quali, sessionmsg
from bot.services.game import settle_pending
from bot.utils.dates import format_dt, parse_dt, race_sessions

log = logging.getLogger(__name__)

REMIND_SESSIONS = ("sprint_quali", "sprint", "quali", "race")
TICK_SECONDS = 60
LIVE_WINDOW = timedelta(minutes=10)      # «стартует сейчас» не позже чем через 10 минут
RESULT_SESSIONS = ("fp1", "fp2", "fp3", "sprint", "quali", "race")
# сколько после старта сессии ещё ждём итоги: практики быстро теряют ценность, гонку ждём дольше
RESULT_WINDOWS = {"fp1": timedelta(hours=12), "fp2": timedelta(hours=12), "fp3": timedelta(hours=12),
                  "sprint": timedelta(hours=36), "quali": timedelta(hours=36), "race": timedelta(hours=48)}


class Notifier:
    def __init__(self, db, f1, send, settle_interval=1800):
        self.db = db
        self.f1 = f1
        self.send = send
        self.settle_interval = timedelta(seconds=settle_interval)
        self._next_settle = datetime.min.replace(tzinfo=timezone.utc)
        self._next_season = datetime.min.replace(tzinfo=timezone.utc)
        self._startup = True
        self._seen = set()  # метки, уже обработанные в памяти: не дёргаем базу каждую минуту

    async def _first_time(self, marker):
        """True, если метку видим впервые (и записываем её)."""
        if marker in self._seen:
            return False
        self._seen.add(marker)
        if await self.db.was_sent(marker):
            return False
        await self.db.mark_sent(marker)
        return True

    async def run(self):
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Ошибка в цикле уведомлений")
            await asyncio.sleep(TICK_SECONDS)

    async def tick(self, now=None):
        now = now or datetime.now(timezone.utc)
        await self._reminders(now)
        await self._session_results(now)
        await self._settle(now)
        await self._settle_season(now)

    # ---------- напоминания ----------
    async def _reminders(self, now):
        race = await self.f1.get_next_race()
        if not race:
            return
        sessions = dict(race_sessions(race))
        for key in REMIND_SESSIONS:
            dt = sessions.get(key)
            if dt is None:
                continue
            for lead in ("1h", "0"):
                if lead == "1h":
                    due = dt - timedelta(hours=1) <= now < dt
                else:
                    due = dt <= now < dt + LIVE_WINDOW
                if not due:
                    continue
                marker = f"{race['season']}:{race['round']}:{key}:{lead}"
                if not await self._first_time(marker):  # отметка до рассылки: не слать дважды
                    continue
                await self._broadcast(self._reminder_text(race, key, dt, lead), kind="remind")

    @staticmethod
    def _reminder_text(race, key, dt, lead):
        def build(lang, tz):
            fields = dict(
                session=t(lang, f"session_{key}"),
                race=html.escape(race["raceName"]),
            )
            if lead == "1h":
                return t(lang, "notif_soon", time=format_dt(dt, tz, lang), tz=tz, **fields)
            return t(lang, "notif_live", **fields)
        return build

    async def _broadcast(self, build, extra=None, kind=None):
        """extra(lang) -> дополнительные параметры отправки (например, картинка).
        kind: вид сообщения (remind/results/...), у каждого человека есть свой выключатель."""
        for user in await self.db.notify_users(kind):
            tz = user["tz"] or DEFAULT_TIMEZONE
            more = extra(user["lang"]) if extra else {}
            await self.send(user["id"], build(user["lang"], tz), user["lang"], **more)
            await asyncio.sleep(0.05)  # ~20 сообщений в секунду, лимит Telegram — 30

    # ---------- итоги сессий: практики, спринт, квалификация, гонка ----------
    @staticmethod
    def _results_marker(race, key):
        base = f"{race['season']}:{race['round']}"
        return {"quali": f"{base}:quali_results", "race": f"{base}:results"}.get(key, f"{base}:{key}_results")

    async def _session_data(self, race, key):
        """(строки для сообщения, исходные данные) или None, если итогов ещё нет."""
        season, rnd = race["season"], race["round"]
        if key == "quali":
            data = await self.f1.get_qualifying_race(season, rnd)
            return (sessionmsg.rows_from_quali(data["QualifyingResults"]), data["QualifyingResults"]) if data else None
        if key in ("race", "sprint"):
            field = "Results" if key == "race" else "SprintResults"
            data = await (self.f1.get_race_results(season, rnd) if key == "race" else self.f1.get_sprint_results(season, rnd))
            results = (data or {}).get(field)
            return (sessionmsg.rows_from_race(results), results) if results else None
        rows = await self.f1.get_practice_rows(season, rnd, key)
        return (rows, None) if rows else None

    async def _session_results(self, now):
        """Итоги каждой завершившейся сессии. Шлём только когда в источнике уже есть времена:
        пока их нет, ничего не отправляем и не отмечаем, проверим снова на следующем тике."""
        for race in await self.f1.get_schedule():
            for key, start in race_sessions(race):
                if key not in RESULT_SESSIONS:
                    continue
                ended = start + timedelta(minutes=ics.DURATION.get(key, 60))
                if not (ended <= now < start + RESULT_WINDOWS[key]):
                    continue
                marker = self._results_marker(race, key)
                if marker in self._seen:
                    continue
                data = await self._session_data(race, key)
                if not data or not sessionmsg.has_times(data[0]):
                    continue
                if not await self._first_time(marker):
                    continue
                rows, raw = data
                name = race["raceName"]
                await self._broadcast(lambda lang, tz, k=key, n=name, r=rows: sessionmsg.format_message(lang, k, n, r), kind="results")
                await self._fan_session(race, key, raw)

    async def _fan_session(self, race, key, raw):
        base = f"{race['season']}:{race['round']}"
        if key == "quali" and raw:
            rows = {r["id"]: r for r in quali.build_rows(raw)}
            await self._fan_notes(f"{base}:fan_quali", lambda lang, d: fans.quali_note(lang, rows[d]) if d in rows else None)
        elif key == "race" and raw:
            by_driver = {r["Driver"]["driverId"]: r for r in raw}
            await self._fan_notes(f"{base}:fan_race", lambda lang, d: fans.race_note(lang, by_driver[d]) if d in by_driver else None)

    # ---------- любимые пилоты ----------
    async def _fan_notes(self, marker, note_for):
        """Личное сообщение каждому, кто выбрал любимого пилота. note_for(lang, driver_id) -> текст или None."""
        if not await self._first_time(marker):
            return
        for fan in await self.db.favorite_fans():
            text = note_for(fan["lang"], fan["fav_driver"])
            if text:
                await self.send(fan["id"], text, fan["lang"])
                await asyncio.sleep(0.05)

    # ---------- прогнозы на сезон ----------
    async def _settle_season(self, now):
        """После последней гонки закрывает прогнозы чемпиона. Заглядываем в базу раз в полчаса."""
        if now < self._next_season:
            return
        self._next_season = now + self.settle_interval
        schedule = await self.f1.get_schedule()
        if not schedule:
            return
        season = str(schedule[0]["season"])
        picks = await self.db.open_season_picks(season)
        last = parse_dt(schedule[-1])
        if not picks or last is None or now < last + timedelta(hours=4):
            return
        drivers = await self.f1.get_standings()
        teams = await self.f1.get_constructor_standings()
        # зачёт обновляется с задержкой: ждём, пока в нём учтены все гонки (сумма побед равна числу этапов),
        # но не дольше трёх суток после финиша
        wins = sum(int(float(r.get("wins", 0) or 0)) for r in drivers)
        if wins < len(schedule) and now < last + timedelta(days=3):
            return
        if not drivers or not teams:
            return
        champs = {
            "drivers": (drivers[0]["Driver"]["driverId"],
                        f'{drivers[0]["Driver"]["givenName"]} {drivers[0]["Driver"]["familyName"]}'),
            "teams": (teams[0]["Constructor"]["constructorId"], teams[0]["Constructor"]["name"]),
        }
        names = {r["Driver"]["driverId"]: f'{r["Driver"]["givenName"]} {r["Driver"]["familyName"]}' for r in drivers}
        names.update({r["Constructor"]["constructorId"]: r["Constructor"]["name"] for r in teams})
        for pick in picks:
            champ_id, champ_name = champs[pick["kind"]]
            won = pick["pick"] == champ_id
            if not await self.db.settle_season_pick(pick["user_id"], season, pick["kind"], won):
                continue
            user = await self.db.get_user(pick["user_id"])
            if not user or not (user["notify"] and user["n_bets"]) or user["banned"]:
                continue
            lang = user["lang"]
            text = t(
                lang, "season_pick_won" if won else "season_pick_lost",
                kind=t(lang, "season_title_" + pick["kind"]),
                pick=html.escape(names.get(pick["pick"], pick["pick"])),
                champion=html.escape(champ_name), reward=pick["reward"],
            )
            await self.send(user["id"], text, lang)
            await asyncio.sleep(0.05)

    # ---------- ставки ----------
    async def _settle(self, now):
        # В базу заглядываем раз в полчаса и только если недавно была гонка
        # (плюс один раз при старте): так бесплатная база успевает засыпать.
        if now < self._next_settle:
            return
        self._next_settle = now + self.settle_interval
        recent = False
        for race in await self.f1.get_schedule():
            dt = parse_dt(race)
            if dt and dt + timedelta(minutes=90) <= now <= dt + timedelta(days=7):
                recent = True
                break
        due, self._startup = self._startup or recent, False
        if not due:
            return
        for bet in await settle_pending(self.db, self.f1, now):
            user = await self.db.get_user(bet["user_id"])
            if not user or not (user["notify"] and user["n_bets"]) or user["banned"]:
                continue
            lang = user["lang"]
            key = {"won": "bet_won", "lost": "bet_lost", "void": "bet_void"}[bet["status"]]
            text = t(
                lang, key,
                race=html.escape(bet["race_name"]),
                kind=t(lang, f"kind_{bet['kind']}"),
                pick=html.escape(bet["pick_name"]),
                stake=bet["stake"],
                payout=bet["payout"],
            )
            await self.send(user["id"], text, lang)
            await asyncio.sleep(0.05)
