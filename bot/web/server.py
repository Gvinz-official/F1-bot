"""aiohttp-сервер: отдаёт мини-приложение (webapp/) и JSON API для него."""
import asyncio
import html
import json
import logging
import random
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import httpx
from aiohttp import web

from bot.config import (
    ADMIN_IDS,
    DEV_MODE,
    FEEDBACK_MAX,
    FEEDBACK_MIN,
    FEEDBACK_PER_DAY,
    LANGS,
    MAX_BET,
    MIN_BET,
    RATE_LIMIT_ANON,
    RATE_LIMIT_READ,
    RATE_LIMIT_WRITE,
    REACTION_DAILY_CAP,
    SEASON_PICK_BASE,
    SEASON_PICK_MAX,
    SEASON_PICK_PER_ROUND,
    WEBAPP_DIR,
)
from bot.services import (
    achievements,
    broadcast,
    compare,
    game,
    history,
    ics,
    pitstops,
    quali,
    quiz,
    replay,
    results as result_rows,
    sharecard,
    title as title_calc,
    wrapped,
)
from bot.services.weather import WeatherClient
from bot.services.models import norm_constructor, norm_result, norm_standing
from bot.utils.dates import parse_dt, race_sessions, to_iso, valid_tz
from bot.db import NOTIFY_KINDS
from bot.web.auth import validate_init_data
from bot.web.security import RateLimiter, add_security_headers, client_ip

log = logging.getLogger(__name__)

DB = web.AppKey("db", object)
F1 = web.AppKey("f1", object)
TOKEN = web.AppKey("token", str)
BOT_USERNAME = web.AppKey("bot_username", str)
REACTION_TOKENS = web.AppKey("reaction_tokens", dict)
SEND_PHOTO = web.AppKey("send_photo", object)
WEATHER = web.AppKey("weather", object)
SHARE_LAST = web.AppKey("share_last", dict)
REPLAYS = web.AppKey("replays", dict)
HISTORY_CACHE = web.AppKey("history_cache", dict)
LIMIT_ANON = web.AppKey("limit_anon", RateLimiter)
LIMIT_READ = web.AppKey("limit_read", RateLimiter)
LIMIT_WRITE = web.AppKey("limit_write", RateLimiter)
NOTIFY_ADMIN = web.AppKey("notify_admin", object)
SEND_USER = web.AppKey("send_user", object)
SHARE_COOLDOWN = 8  # секунд между отправками карточек одному человеку

ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")
YEAR_RE = re.compile(r"^(19[5-9]\d|20\d\d)$")
ROUND_RE = re.compile(r"^\d{1,2}$")
LIGHTS_MS = 3000  # пять огней загораются по одному за 600 мс


# ---------- утилиты ----------
def ok(data=None, status=200):
    return web.json_response(
        data if data is not None else {}, status=status,
        dumps=lambda o: json.dumps(o, ensure_ascii=False),
    )


def err(code, status=400):
    return ok({"error": code}, status)


async def read_json(request):
    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(
            text=json.dumps({"error": "bad_json"}), content_type="application/json"
        )
    return data


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def pretty_id(driver_id):
    return driver_id.replace("_", " ").title()


def race_view(race, now=None):
    now = now or datetime.now(timezone.utc)
    race_dt = parse_dt(race)
    loc = race["Circuit"]["Location"]
    if race_dt:
        done = race_dt + timedelta(hours=3) < now
    else:
        done = race["date"] < now.date().isoformat()
    return {
        "season": race["season"],
        "round": int(race["round"]),
        "name": race["raceName"],
        "circuit": race["Circuit"]["circuitName"],
        "place": loc["locality"],
        "country": loc["country"],
        "date": race["date"],
        "start": to_iso(race_dt),
        "sessions": [{"key": k, "at": to_iso(dt)} for k, dt in race_sessions(race)],
        "done": done,
    }


def bet_view(bet, names):
    return {
        "id": bet["id"],
        "round": bet["round"],
        "season": bet["season"],
        "race": bet["race_name"],
        "kind": bet["kind"],
        "pick": bet["pick"],
        "pick_name": names.get(bet["pick"], pretty_id(bet["pick"])),
        "opponent_name": names.get(bet["opponent"], pretty_id(bet["opponent"]))
        if bet["opponent"] else "",
        "stake": bet["stake"],
        "odds": bet["odds"],
        "status": bet["status"],
        "payout": bet["payout"],
    }


async def load_standings(app):
    return [norm_standing(r) for r in await app[F1].get_standings()]


async def load_markets(app):
    f1 = app[F1]
    standings = await f1.get_standings()
    fallback = [] if standings else await f1.get_season_drivers()
    return game.build_markets(game.drivers_for_markets(standings, fallback))


def reaction_reward(ms):
    if ms < 200:
        return 40
    if ms < 250:
        return 30
    if ms < 300:
        return 20
    if ms < 400:
        return 10
    return 5


# ---------- middleware ----------
@web.middleware
async def errors_mw(request, handler):
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except httpx.HTTPError as e:
        log.warning("F1 API недоступен: %s", e)
        return err("upstream", 502)
    except Exception:
        log.exception("Ошибка в %s", request.path)
        return err("server", 500)


@web.middleware
async def auth_mw(request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)
    app = request.app
    # сначала дешёвый лимит по адресу: перебор подписей и мусорный трафик отсекаются до разбора
    if not app[LIMIT_ANON].allow(client_ip(request)):
        return err("rate_limited", 429)
    header = request.headers.get("Authorization", "")
    user = None
    if header.startswith("tma "):
        user = validate_init_data(header[4:], app[TOKEN])
    elif DEV_MODE:
        try:
            dev_id = int(request.headers.get("X-Dev-User", "1"))
        except ValueError:
            dev_id = 1
        user = {"id": dev_id, "first_name": f"Dev {dev_id}", "language_code": "en"}
    if not user:
        return err("unauthorized", 401)
    # лимиты по подписанному Telegram ID: подделать нельзя, адрес для этого не нужен
    uid = user["id"]
    if not app[LIMIT_READ].allow(uid) or (request.method != "GET" and not app[LIMIT_WRITE].allow(uid)):
        return err("rate_limited", 429)
    name = " ".join(p for p in (user.get("first_name"), user.get("last_name")) if p)[:128]
    request["user"] = await app[DB].upsert_user(
        user["id"], name, user.get("username"), user.get("language_code")
    )
    if request["user"]["banned"]:
        return err("banned", 403)
    return await handler(request)


async def no_cache(request, response):
    response.headers["Cache-Control"] = "no-store" if request.path.startswith("/api/") else "no-cache"


# ---------- страницы ----------
async def index(request):
    return web.FileResponse(WEBAPP_DIR / "index.html")


async def health(request):
    return ok({"ok": True})


# ---------- профиль ----------
async def api_me(request):
    app, u = request.app, request["user"]
    today = datetime.now(timezone.utc).date().isoformat()
    username = app.get(BOT_USERNAME, "")
    friends = await app[DB].friend_ids(u["id"])
    return ok({
        "id": u["id"],
        "name": u["name"],
        "lang": u["lang"],
        "tz": u["tz"],
        "notify": bool(u["notify"]),
        "notif": {k: bool(u[col]) for k, col in NOTIFY_KINDS.items()},
        "is_admin": u["id"] in ADMIN_IDS,
        "coins": u["coins"],
        "streak": u["streak"],
        "daily_available": u["last_daily"] != today,
        "best_reaction": u["best_reaction"],
        "fav_driver": u.get("fav_driver"),
        "fav_team": u.get("fav_team"),
        "friends": len(friends),
        "invite_link": f"https://t.me/{username}?start=ref_{u['id']}" if username else "",
        "limits": {"min_bet": MIN_BET, "max_bet": MAX_BET},
        "plays_left": await app[DB].reaction_plays_left(u["id"], REACTION_DAILY_CAP),
    })


async def api_settings(request):
    u, db = request["user"], request.app[DB]
    body = await read_json(request)
    if "lang" in body:
        if body["lang"] not in LANGS:
            return err("bad_lang")
        await db.set_lang(u["id"], body["lang"])
    if "notify" in body:
        if not isinstance(body["notify"], bool):
            return err("bad_notify")
        await db.set_notify(u["id"], body["notify"])
    if "notif" in body:
        prefs = body["notif"]
        if not isinstance(prefs, dict) or not all(k in NOTIFY_KINDS and isinstance(v, bool) for k, v in prefs.items()):
            return err("bad_notif")
        for k, v in prefs.items():
            await db.set_notif(u["id"], k, v)
    for key in ("fav_driver", "fav_team"):
        if key in body:
            value = body[key]
            if value in (None, ""):
                await db.set_favorite(u["id"], key, None)
            elif isinstance(value, str) and ID_RE.match(value):
                await db.set_favorite(u["id"], key, value)
            else:
                return err("bad_" + key)
    if "tz" in body and body["tz"]:
        if not valid_tz(body["tz"]):
            return err("bad_tz")
        await db.set_tz(u["id"], body["tz"])
    return ok()


async def api_daily(request):
    result = await request.app[DB].claim_daily(request["user"]["id"])
    if result is None:
        return err("already_claimed", 409)
    return ok(result)


# ---------- данные о сезоне ----------
async def api_favorite(request):
    """Карточка любимого пилота (с подиумами и поулами) и любимой команды."""
    app, u = request.app, request["user"]
    f1 = app[F1]
    out = {"driver": None, "team": None}
    if u.get("fav_driver"):
        driver = next((d for d in await load_standings(app) if d["id"] == u["fav_driver"]), None)
        if driver:
            try:
                stats = await f1.get_driver_season_stats(driver["id"])
            except httpx.HTTPError:
                stats = {}
            last = await f1.get_last_results()
            row = next((norm_result(r) for r in (last or {}).get("Results", [])
                        if r["Driver"]["driverId"] == driver["id"]), None)
            out["driver"] = dict(
                driver, podiums=stats.get("podiums"), poles=stats.get("poles"),
                last={"pos": row["pos"], "grid": row["grid"], "race": last["raceName"]} if row else None,
            )
    if u.get("fav_team"):
        teams = [norm_constructor(r) for r in await f1.get_constructor_standings()]
        out["team"] = next((t for t in teams if t["id"] == u["fav_team"]), None)
    return ok(out)


async def title_state(app, kind):
    """Зачёт и число оставшихся этапов: -> (сводка борьбы за титул, этапов осталось)."""
    f1 = app[F1]
    if kind == "drivers":
        rows = await load_standings(app)
    else:
        rows = [norm_constructor(r) for r in await f1.get_constructor_standings()]
    schedule = await f1.get_schedule()
    st_round = getattr(f1, "standings_round", None)  # оставшиеся этапы считаем от последнего учтённого в зачёте
    now = datetime.now(timezone.utc)
    left = [r for r in schedule if (int(r["round"]) > st_round if st_round else not race_view(r, now)["done"])]
    sprints = sum(1 for r in left if r.get("Sprint") or r.get("SprintQualifying") or r.get("SprintShootout"))
    return title_calc.title_fight(rows, len(left), sprints, kind), len(left)


async def api_title(request):
    """Борьба за титул: кто ещё может стать чемпионом по оставшимся очкам."""
    kind = request.query.get("kind", "drivers")
    if kind not in ("drivers", "teams"):
        return err("bad_request")
    fight, _ = await title_state(request.app, kind)
    return ok(fight)


# ---------- прогноз чемпиона сезона ----------
def season_pick_reward(left):
    """Чем раньше прогноз, тем больше награда: база + бонус за каждый оставшийся этап."""
    return min(SEASON_PICK_MAX, SEASON_PICK_BASE + SEASON_PICK_PER_ROUND * max(left, 0))


async def current_season(app):
    schedule = await app[F1].get_schedule()
    return str(schedule[0]["season"]) if schedule else str(datetime.now(timezone.utc).year)


async def api_season_pick(request):
    app, u = request.app, request["user"]
    kind = request.query.get("kind", "drivers")
    if kind not in ("drivers", "teams"):
        return err("bad_request")
    fight, left = await title_state(app, kind)
    season = await current_season(app)
    mine = await app[DB].user_season_pick(u["id"], season, kind)
    names = {r["id"]: r["name"] for r in fight["rows"]}
    is_open = bool(fight["rows"]) and left > 0 and not fight["clinched"]
    return ok({
        "season": season, "kind": kind, "open": is_open, "reward": season_pick_reward(left), "left": left,
        "pick": {"id": mine["pick"], "name": names.get(mine["pick"], pretty_id(mine["pick"])),
                 "status": mine["status"], "reward": mine["reward"]} if mine else None,
        "candidates": [
            {"id": r["id"], "name": r["name"], "code": r.get("code", ""), "points": r["points"], "team_id": r.get("team_id", r["id"])}
            for r in fight["rows"] if r["alive"]
        ] if is_open and not mine else [],
    })


async def api_season_pick_set(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    kind, pick = body.get("kind"), body.get("pick")
    if kind not in ("drivers", "teams") or not isinstance(pick, str) or not ID_RE.match(pick):
        return err("bad_request")
    fight, left = await title_state(app, kind)
    if not (fight["rows"] and left > 0 and not fight["clinched"]):
        return err("closed", 409)
    if pick not in {r["id"] for r in fight["rows"] if r["alive"]}:
        return err("bad_pick")
    reward = season_pick_reward(left)
    status = await app[DB].place_season_pick(u["id"], await current_season(app), kind, pick, reward)
    if status != "ok":
        return err(status, 409)
    return ok({"reward": reward})


# ---------- сравнение пилотов ----------
async def api_compare(request):
    app = request.app
    a_id, b_id = request.query.get("a", ""), request.query.get("b", "")
    if not (ID_RE.match(a_id) and ID_RE.match(b_id)) or a_id == b_id:
        return err("bad_request")
    standings = {d["id"]: d for d in await load_standings(app)}
    if a_id not in standings or b_id not in standings:
        return err("not_found", 404)
    f1 = app[F1]

    async def optional(coro):
        try:
            return await coro
        except httpx.HTTPError:
            return None  # статистика необязательна: без неё строки просто пропадают

    async def side(did):
        season, career = await asyncio.gather(
            optional(f1.get_driver_season_stats(did)), optional(f1.get_driver_career(did)))
        return {"standing": standings[did], "season": season, "career": career}

    a, b = await asyncio.gather(side(a_id), side(b_id))
    progress_data = await optional(f1.get_points_progress())

    def head(side_):
        st = side_["standing"]
        return {k: st.get(k, "") for k in ("id", "name", "code", "number", "team", "team_id")}

    return ok({
        "a": head(a), "b": head(b), "rows": compare.build_compare(a, b),
        "h2h": compare.points_head_to_head(progress_data, a_id, b_id) if progress_data else None,
    })


# ---------- трасса, погода, пит-стопы ----------
async def find_race(app, rnd):
    if not ROUND_RE.match(rnd or ""):
        return None
    return next((r for r in await app[F1].get_schedule() if int(r["round"]) == int(rnd)), None)


async def api_circuit(request):
    app = request.app
    race = await find_race(app, request.query.get("round"))
    if race is None:
        return err("not_found", 404)
    circuit = race["Circuit"]
    loc = circuit.get("Location", {})
    try:
        winners = await app[F1].get_circuit_winners(circuit.get("circuitId", ""))
    except httpx.HTTPError:
        winners = []
    return ok({
        "id": circuit.get("circuitId", ""), "name": circuit.get("circuitName", ""),
        "place": loc.get("locality", ""), "country": loc.get("country", ""),
        "winners": winners,
    })


async def api_weather(request):
    app = request.app
    race = await find_race(app, request.query.get("round"))
    if race is None:
        return err("not_found", 404)
    try:
        return ok(await app[WEATHER].weekend(race))
    except (KeyError, ValueError):
        return ok({"status": "unavailable", "days": []})


async def api_pitstops(request):
    app = request.app
    season, rnd = request.query.get("season", ""), request.query.get("round", "")
    if not YEAR_RE.match(season) or not ROUND_RE.match(rnd):
        return err("bad_request")
    f1 = app[F1]
    stops = await f1.get_pitstops(season, rnd)
    names = {}
    if stops:
        try:
            race = await f1.get_results_any(season, rnd)
        except httpx.HTTPError:
            race = None
        for r in (race or {}).get("Results", []):
            d = r.get("Driver", {})
            if d.get("driverId"):
                names[d["driverId"]] = f"{d.get('givenName', '')} {d.get('familyName', '')}".strip()
    return ok(pitstops.summarize(stops, names))


async def api_progress(request):
    kind = request.query.get("kind", "drivers")
    top = request.query.get("top", "6")
    if kind not in ("drivers", "teams") or not top.isdigit():
        return err("bad_request")
    data = await request.app[F1].get_points_progress()
    return ok({"rounds": data["rounds"], "series": data[kind][: max(1, min(int(top), 22))]})


async def calendar_ics(request):
    """Календарь сезона для подписки. Открытый адрес: календарные приложения не умеют авторизацию."""
    lang = request.query.get("lang", "en")
    if lang not in LANGS:
        lang = "en"
    alarm = request.query.get("alarm", "30")
    alarm = int(alarm) if alarm.isdigit() and int(alarm) <= 1440 else 30
    body = ics.build_ics(await request.app[F1].get_schedule(), lang, alarm)
    return web.Response(
        text=body, content_type="text/calendar", charset="utf-8",
        headers={"Content-Disposition": 'inline; filename="f1.ics"'},
    )


async def api_calendar(request):
    f1 = request.app[F1]
    now = datetime.now(timezone.utc)
    races = [race_view(r, now) for r in await f1.get_schedule()]
    nxt = await f1.get_next_race()
    return ok({"races": races, "next_round": int(nxt["round"]) if nxt else None})


async def api_last(request):
    last = await request.app[F1].get_last_results()
    if not last:
        return ok({"race": None, "rows": []})
    return ok({
        "race": {"season": last["season"], "round": int(last["round"]),
                 "name": last["raceName"], "date": last["date"]},
        "rows": [norm_result(r) for r in last["Results"]],
    })


async def api_qualifying(request):
    f1 = request.app[F1]
    data = await f1.get_latest_qualifying()
    if not data:
        return ok({"race": None, "rows": [], "summary": None, "weekend": False})
    nxt = await f1.get_next_race()
    results = data["QualifyingResults"]
    return ok({
        "race": {"season": data["season"], "round": int(data["round"]), "name": data["raceName"], "date": data["date"]},
        "rows": quali.build_rows(results),
        "summary": quali.summary(results),
        "has_times": quali.has_times(results),
        "weekend": bool(nxt and nxt["round"] == data["round"]),
    })


async def api_standings_drivers(request):
    """Только пилоты из зачёта, то есть те, кто стартовал в гонках сезона.
    Список «пилотов сезона» не годится: в него входят резервные и тестовые пилоты."""
    return ok({"rows": await load_standings(request.app)})


async def api_standings_teams(request):
    rows = await request.app[F1].get_constructor_standings()
    return ok({"rows": [norm_constructor(r) for r in rows]})


async def api_driver(request):
    driver_id = request.match_info["id"]
    if not ID_RE.match(driver_id):
        return err("bad_id")
    app = request.app
    current = next((d for d in await load_standings(app) if d["id"] == driver_id), None)
    try:
        career = await app[F1].get_driver_career(driver_id)
    except httpx.HTTPError:
        career = None
    return ok({"current": current, "career": career})


async def api_team(request):
    team_id = request.match_info["id"]
    if not ID_RE.match(team_id):
        return err("bad_id")
    app = request.app
    rows = [norm_constructor(r) for r in await app[F1].get_constructor_standings()]
    current = next((r for r in rows if r["id"] == team_id), None)
    drivers = [d for d in await load_standings(app) if d["team_id"] == team_id]
    try:
        career = await app[F1].get_constructor_career(team_id)
    except httpx.HTTPError:
        career = None
    return ok({"current": current, "drivers": drivers, "career": career})


async def api_driver_totals(request):
    driver_id = request.match_info["id"]
    if not ID_RE.match(driver_id):
        return err("bad_id")
    return ok(await request.app[F1].get_driver_totals(driver_id))


async def api_photos(request):
    try:
        return ok({"photos": await request.app[F1].get_photos()})
    except Exception as e:  # фото необязательны: без них интерфейс показывает номер
        log.info("фото пилотов недоступны: %s", e)
        return ok({"photos": {}})


async def api_rounds(request):
    season = request.query.get("season", "")
    if not YEAR_RE.match(season):
        return err("bad_request")
    races = await request.app[F1].get_season_rounds(season)
    return ok({"season": season, "rounds": [
        {"round": int(r["round"]), "name": r["raceName"], "date": r["date"]} for r in races
    ]})


async def api_results(request):
    season = request.query.get("season", "")
    rnd = request.query.get("round", "")
    kind = request.query.get("kind", "race")
    if not YEAR_RE.match(season) or not ROUND_RE.match(rnd) or kind not in ("race", "quali", "sprint"):
        return err("bad_request")
    f1 = request.app[F1]
    if kind == "quali":
        race = await f1.get_qualifying_race(season, rnd)
        rows = result_rows.quali_rows(race["QualifyingResults"]) if race else []
    elif kind == "sprint":
        race = await f1.get_sprint_results(season, rnd)
        rows = result_rows.race_rows(race["SprintResults"]) if race else []
    else:
        race = await f1.get_results_any(season, rnd)
        rows = result_rows.race_rows(race["Results"]) if race else []
    meta = {"season": season, "round": int(rnd), "name": race["raceName"], "date": race["date"]} if race else None
    return ok({"kind": kind, "race": meta, "rows": rows})


async def api_live(request):
    """Хронометраж из OpenF1. Если источник недоступен, честно говорим об этом, ничего не имитируя."""
    try:
        snap = await request.app[F1].get_live()
    except Exception as e:
        log.warning("живые данные недоступны: %s", e)
        return ok({"available": False, "reason": "source_error"})
    return ok(snap or {"available": False, "reason": "no_session"})


# ---------- ставки ----------
async def api_markets(request):
    app, u = request.app, request["user"]
    race = await app[F1].get_next_race()
    if not race:
        return ok({"race": None})
    markets = await load_markets(app)
    names = {e["id"]: e["name"] for e in markets["winner"]}
    mine = await app[DB].user_bets(u["id"], season=race["season"], rnd=race["round"])
    closes = game.betting_closes_at(race)
    return ok({
        "race": race_view(race),
        "open": game.is_betting_open(race),
        "closes_at": to_iso(closes),
        "markets": markets,
        "my_bets": [bet_view(b, names) for b in mine],
        "coins": u["coins"],
    })


async def api_bet(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    kind, pick, stake = body.get("kind"), body.get("pick"), body.get("stake")
    ref = body.get("ref") or ""
    if kind not in game.KINDS or not isinstance(pick, str) or not isinstance(ref, str):
        return err("bad_request")
    if not is_int(stake) or not MIN_BET <= stake <= MAX_BET:
        return err("bad_stake")
    race = await app[F1].get_next_race()
    if not race or not game.is_betting_open(race):
        return err("closed", 409)
    markets = await load_markets(app)
    selection = game.find_selection(markets, kind, pick, ref if kind == "h2h" else "")
    if selection is None:
        return err("bad_pick")
    odds, opponent, ref = selection
    status, coins = await app[DB].place_bet(
        u["id"], race["season"], int(race["round"]), race["raceName"],
        kind, pick, ref, opponent, stake, odds,
    )
    if status != "ok":
        return err(status, 409)
    return ok({"coins": coins, "odds": odds})


async def api_bet_history(request):
    app, u = request.app, request["user"]
    standings = await load_standings(app)
    names = {d["id"]: d["name"] for d in standings}
    bets = await app[DB].user_bets(u["id"], limit=40)
    return ok({"bets": [bet_view(b, names) for b in bets]})


# ---------- игра «Старт» ----------
async def api_reaction_start(request):
    app, u = request.app, request["user"]
    tokens = app[REACTION_TOKENS]
    now = time.monotonic()
    for key in [k for k, v in tokens.items() if now - v[1] > 120]:
        tokens.pop(key, None)
    delay = random.randint(900, 2800)
    token = secrets.token_urlsafe(12)
    tokens[token] = (u["id"], now, delay)
    return ok({
        "token": token, "delay_ms": delay, "lights_ms": LIGHTS_MS,
        "plays_left": await app[DB].reaction_plays_left(u["id"], REACTION_DAILY_CAP),
    })


async def api_reaction_finish(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    ms = body.get("reaction_ms")
    entry = app[REACTION_TOKENS].pop(body.get("token"), None)
    if entry is None or entry[0] != u["id"] or not is_int(ms):
        return err("bad_token")
    _, started, delay = entry
    elapsed = (time.monotonic() - started) * 1000
    if not 100 <= ms <= 5000 or elapsed < LIGHTS_MS + delay + ms - 150:
        return err("invalid_time")
    result = await app[DB].record_reaction(
        u["id"], ms, reaction_reward(ms), REACTION_DAILY_CAP
    )
    result["reaction_ms"] = ms
    return ok(result)


# ---------- админка (только ADMIN_IDS; проверка по подписанному ID) ----------
MAX_GRANT = 100_000


def admin_only(handler):
    async def wrapper(request):
        uid = request["user"]["id"]
        if uid not in ADMIN_IDS:
            log.warning("Попытка доступа к админке: %s", uid)
            return err("forbidden", 403)
        return await handler(request)
    return wrapper


def user_view(u):
    return {"id": u["id"], "name": u["name"], "username": u.get("username"), "lang": u["lang"], "coins": u["coins"],
            "streak": u["streak"], "notify": bool(u["notify"]), "banned": bool(u["banned"]),
            "created_at": u["created_at"], "last_seen": u.get("last_seen")}


@admin_only
async def api_admin_stats(request):
    db = request.app[DB]
    data = await db.stats()
    data["signups"] = await db.signups_series(14)
    return ok(data)


@admin_only
async def api_admin_users(request):
    sort = request.query.get("sort", "new")
    if sort not in ("new", "coins", "active"):
        return err("bad_request")
    return ok({"items": [user_view(u) for u in await request.app[DB].list_users(sort, 15)]})


@admin_only
async def api_admin_log(request):
    rows = await request.app[DB].recent_admin_log(30)
    return ok({"items": [{"id": r["id"], "action": r["action"], "target": r["target"], "detail": r["detail"],
                          "created_at": r["created_at"]} for r in rows]})


@admin_only
async def api_admin_reply(request):
    app, admin = request.app, request["user"]
    fid = request.match_info["id"]
    body = await read_json(request)
    text = body.get("text")
    if not fid.isdigit() or not isinstance(text, str) or not 1 <= len(text.strip()) <= 1000:
        return err("bad_request")
    send = app.get(SEND_USER)
    if send is None:
        return err("unavailable", 503)
    fb = await app[DB].get_feedback(fid)
    if fb is None:
        return err("not_found", 404)
    if not await send(fb["user_id"], "💬 " + html.escape(text.strip())):
        return err("undeliverable", 409)
    await app[DB].set_feedback_status(fb["id"], "read")
    await app[DB].log_admin(admin["id"], "reply", fb["user_id"], text.strip()[:200])
    return ok()


@admin_only
async def api_admin_broadcast(request):
    """confirm=false: только число получателей; test=true: отправить текст самому себе; confirm=true: рассылка всем."""
    app, admin = request.app, request["user"]
    body = await read_json(request)
    text = body.get("text")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 3500:
        return err("bad_request")
    text = text.strip()
    send = app.get(SEND_USER)
    if send is None:
        return err("unavailable", 503)
    if body.get("test") is True:
        return ok({"sent": bool(await send(admin["id"], text))})
    n = len(await app[DB].notify_users())
    if body.get("confirm") is not True:
        return ok({"recipients": n})
    broadcast.start(send, app[DB], admin["id"], text, None)
    return ok({"started": True, "recipients": n})


@admin_only
async def api_admin_feedback(request):
    status = request.query.get("status", "new")
    if status not in ("new", "read", "all"):
        return err("bad_request")
    rows = await request.app[DB].list_feedback(None if status == "all" else status, 50)
    return ok({"items": [{"id": r["id"], "user_id": r["user_id"], "name": r["name"], "username": r["username"],
                          "text": r["text"], "status": r["status"], "created_at": r["created_at"]} for r in rows]})


@admin_only
async def api_admin_feedback_read(request):
    fid = request.match_info["id"]
    if not fid.isdigit():
        return err("bad_request")
    if not await request.app[DB].set_feedback_status(fid, "read"):
        return err("not_found", 404)
    await request.app[DB].log_admin(request["user"]["id"], "feedback_read", fid)
    return ok()


@admin_only
async def api_admin_user(request):
    u = await request.app[DB].find_user(request.query.get("q", "")[:64])
    return ok({"user": user_view(u) if u else None})


@admin_only
async def api_admin_grant(request):
    app, admin = request.app, request["user"]
    body = await read_json(request)
    uid, amount = body.get("user_id"), body.get("amount")
    if not is_int(uid) or not is_int(amount) or amount == 0 or abs(amount) > MAX_GRANT:
        return err("bad_request")
    coins = await app[DB].grant_coins(uid, amount)
    if coins is None:
        return err("not_found", 404)
    await app[DB].log_admin(admin["id"], "grant", uid, str(amount))
    return ok({"coins": coins})


@admin_only
async def api_admin_ban(request):
    app, admin = request.app, request["user"]
    body = await read_json(request)
    uid, banned = body.get("user_id"), body.get("banned")
    if not is_int(uid) or not isinstance(banned, bool):
        return err("bad_request")
    if uid in ADMIN_IDS:
        return err("cannot_ban_admin", 409)
    if not await app[DB].set_banned(uid, banned):
        return err("not_found", 404)
    await app[DB].log_admin(admin["id"], "ban" if banned else "unban", uid)
    return ok()


# ---------- межсезонье: викторина, повторы, история, итоги сезона ----------
def today_utc():
    return datetime.now(timezone.utc).date()


async def api_quiz(request):
    app, u = request.app, request["user"]
    day = today_utc().isoformat()
    data = await quiz.get_day(app[DB], app[F1], day)
    answers = await app[DB].quiz_answers(u["id"], day)
    items = quiz.public_view(data, u["lang"], answers)
    return ok({"day": day, "reward": quiz.REWARD, "questions": items, "done": len(answers) >= len(items),
               "earned": sum(a["reward"] for a in answers.values()), "totals": await app[DB].quiz_totals(u["id"])})


async def api_quiz_answer(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    idx, choice = body.get("idx"), body.get("choice")
    day = today_utc().isoformat()
    data = await quiz.get_day(app[DB], app[F1], day)
    if not is_int(idx) or not is_int(choice) or not 0 <= idx < len(data["qs"]):
        return err("bad_request")
    q = data["qs"][idx]
    if not 0 <= choice < len(q["opts"]["en"]):
        return err("bad_request")
    correct = choice == q["correct"]
    status, coins = await app[DB].record_quiz_answer(u["id"], day, idx, choice, correct, quiz.REWARD)
    if status == "duplicate":
        return err("already_answered", 409)
    items, fresh = await achievements.refresh(app[DB], u["id"])
    return ok({"correct": correct, "right": q["correct"], "reward": quiz.REWARD if correct else 0, "coins": coins, "new": fresh})


async def api_history(request):
    app = request.app
    today = today_utc()
    cache = app[HISTORY_CACHE]
    if cache.get("day") != today:
        try:
            cache.update(day=today, items=await history.this_week(app[F1], today))
        except Exception as e:  # блок необязателен
            log.info("История недоступна: %s", e)
            return ok({"items": []})
    return ok({"items": cache["items"]})


async def api_replay_new(request):
    app, u = request.app, request["user"]
    day = today_utc().isoformat()
    left = replay.DAILY_PLAYS - await app[DB].replay_today(u["id"], day)
    if left <= 0:
        return err("replay_limit", 429)
    tokens = app[REPLAYS]
    now = time.monotonic()
    for key in [k for k, v in tokens.items() if now - v["at"] > 1800]:
        tokens.pop(key, None)
    race = await replay.pick_race(app[F1])
    if race is None:
        return err("upstream", 502)
    token = secrets.token_urlsafe(12)
    tokens[token] = {"user": u["id"], "at": now, "season": race["season"], "round": race["round"], "podium": race["podium"],
                     "ids": {d["id"] for d in race["drivers"]}, "names": {d["id"]: d["name"] for d in race["drivers"]}}
    return ok({"token": token, "plays_left": left - 1,
               "race": {"name": race["name"], "season": race["season"]}, "drivers": race["drivers"]})


async def api_replay_guess(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    guess = body.get("guess")
    entry = app[REPLAYS].get(body.get("token")) if isinstance(body.get("token"), str) else None
    if entry is None or entry["user"] != u["id"]:
        return err("bad_token")
    if not (isinstance(guess, list) and len(guess) == 3 and all(isinstance(g, str) for g in guess)
            and len(set(guess)) == 3 and all(g in entry["ids"] for g in guess)):
        return err("bad_request")
    app[REPLAYS].pop(body["token"], None)  # одноразовый: повторно очки не начислить
    points, exact = replay.score(guess, entry["podium"])
    await app[DB].record_replay(u["id"], today_utc().isoformat(), entry["season"], entry["round"], points, exact)
    items, fresh = await achievements.refresh(app[DB], u["id"])
    return ok({"points": points, "exact": exact, "podium": [{"id": p, "name": entry["names"][p]} for p in entry["podium"]],
               "new": fresh, "totals": await app[DB].replay_totals(u["id"])})


async def wrapped_season(app):
    """Сезон для итогов: текущий, если в нём уже есть гонки, иначе прошедший."""
    schedule = await app[F1].get_schedule()
    if not schedule:
        return str(today_utc().year - 1)
    season = int(schedule[0]["season"])
    return str(season if schedule[0]["date"] <= today_utc().isoformat() else season - 1)


async def wrapped_for(app, user_id):
    season = await wrapped_season(app)
    stats = await app[DB].wrapped_stats(user_id, season)
    return wrapped.build(stats, await app[DB].quiz_totals(user_id), await app[DB].replay_totals(user_id), season)


async def api_wrapped(request):
    return ok(await wrapped_for(request.app, request["user"]["id"]))


async def api_fun(request):
    """Сводка для главной межсезонья: прогресс викторины и повторов."""
    app, u = request.app, request["user"]
    day = today_utc().isoformat()
    answers = await app[DB].quiz_answers(u["id"], day)
    return ok({"quiz_done": len(answers), "quiz_total": quiz.PER_DAY, "reward": quiz.REWARD,
               "replay_left": replay.DAILY_PLAYS - await app[DB].replay_today(u["id"], day),
               "totals": {"quiz": await app[DB].quiz_totals(u["id"]), "replay": await app[DB].replay_totals(u["id"])}})


# ---------- предложения ----------
async def api_feedback(request):
    """Предложение от пользователя: сохраняем в базу и пересылаем владельцу в Telegram."""
    app, u = request.app, request["user"]
    body = await read_json(request)
    text = body.get("text")
    if not isinstance(text, str):
        return err("bad_request")
    # убираем управляющие символы и лишние пробелы; пустое и слишком короткое не принимаем
    text = "".join(ch for ch in text if ch in "\n\t" or ch.isprintable()).strip()
    if len(text) < FEEDBACK_MIN:
        return err("too_short")
    if len(text) > FEEDBACK_MAX:
        return err("too_long")
    status, fid = await app[DB].add_feedback(u["id"], text, FEEDBACK_PER_DAY)
    if status == "limit":
        return err("feedback_limit", 429)
    notify = app.get(NOTIFY_ADMIN)
    if notify is not None:
        who = html.escape(u["name"] or "?") + (f" @{html.escape(u['username'])}" if u.get("username") else "")
        try:
            await notify(f"💡 <b>Предложение #{fid}</b> от {who} (<code>{u['id']}</code>)\n\n{html.escape(text)}")
        except Exception:
            log.exception("Не удалось переслать предложение владельцу")  # в базе оно уже есть
    return ok({"id": fid})


# ---------- достижения ----------
async def api_achievements(request):
    items, fresh = await achievements.refresh(request.app[DB], request["user"]["id"])
    return ok({"items": items, "new": fresh})


# ---------- лиги друзей ----------
def league_view(lg, bot_username):
    link = f"https://t.me/{bot_username}?start=lg_{lg['code']}" if bot_username else ""
    return {
        "id": lg["id"], "name": lg["name"], "code": lg["code"], "members": lg["members"],
        "owner": bool(lg.get("is_owner")), "invite_link": link,
    }


LEAGUE_ERRORS = {"bad_name": 400, "limit": 409, "not_found": 404, "full": 409}


async def api_leagues(request):
    app, u = request.app, request["user"]
    rows = await app[DB].user_leagues(u["id"])
    return ok({"leagues": [league_view(r, app.get(BOT_USERNAME, "")) for r in rows]})


async def api_league_create(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    name = body.get("name")
    if not isinstance(name, str):
        return err("bad_name")
    status, lg = await app[DB].create_league(u["id"], name)
    if status != "ok":
        return err(status, LEAGUE_ERRORS.get(status, 400))
    return ok(league_view(lg, app.get(BOT_USERNAME, "")), 201)


async def api_league_join(request):
    app, u = request.app, request["user"]
    body = await read_json(request)
    code = body.get("code")
    if not isinstance(code, str):
        return err("not_found", 404)
    status, lg = await app[DB].join_league(u["id"], code)
    if status not in ("ok", "already"):
        return err(status, LEAGUE_ERRORS.get(status, 400))
    return ok({**league_view(lg, app.get(BOT_USERNAME, "")), "status": status})


async def api_league_leave(request):
    app, u = request.app, request["user"]
    lid = request.match_info["id"]
    if not ROUND_RE.match(lid):
        return err("bad_request")
    if not await app[DB].leave_league(u["id"], int(lid)):
        return err("not_found", 404)
    return ok()


async def api_league(request):
    app, u = request.app, request["user"]
    lid = request.match_info["id"]
    board = request.query.get("board", "coins")
    if not ROUND_RE.match(lid) or board not in ("coins", "reaction", "quiz"):
        return err("bad_request")
    lg = await app[DB].get_league(int(lid), u["id"])
    if lg is None:
        return err("not_found", 404)
    ids = await app[DB].league_member_ids(lg["id"])
    rows = await app[DB].leaderboard(board, ids, 50)
    return ok({
        **league_view(lg, app.get(BOT_USERNAME, "")),
        "rows": [{"rank": r["rank"], "name": r["name"], "value": r["value"], "me": r["id"] == u["id"]} for r in rows],
    })


# ---------- карточки для друзей ----------
async def api_share(request):
    """Рисует карточку и присылает её человеку в личный чат с ботом: оттуда её легко переслать."""
    app, u = request.app, request["user"]
    send = app.get(SEND_PHOTO)
    if send is None:
        return err("unavailable", 503)
    body = await read_json(request)
    kind = body.get("kind")
    if kind not in ("bet", "reaction", "profile", "wrapped"):
        return err("bad_request")
    now = time.monotonic()
    last = app[SHARE_LAST]
    if now - last.get(u["id"], -1e9) < SHARE_COOLDOWN:
        return err("too_fast", 429)
    db, lang = app[DB], u["lang"]
    data = {"name": u["name"]}
    if kind == "reaction":
        if not u.get("best_reaction"):
            return err("nothing_to_share", 409)
        last_ms = body.get("ms")
        data.update(ms=last_ms if is_int(last_ms) and 100 <= last_ms <= 5000 else u["best_reaction"],
                    best=u["best_reaction"], streak=u["streak"])
    elif kind == "bet":
        bet_id = body.get("bet_id")
        bet = await db.get_bet(u["id"], bet_id) if is_int(bet_id) else None
        if bet is None:
            return err("not_found", 404)
        names = {d["id"]: d["name"] for d in await load_standings(app)}
        view = bet_view(bet, names)
        data.update(race=view["race"], kind=view["kind"], pick_name=view["pick_name"],
                    opponent_name=view["opponent_name"], odds=view["odds"], stake=view["stake"])
    elif kind == "wrapped":
        w = await wrapped_for(app, u["id"])
        data.update(season=w["season"], bets_won=w["bets"]["won"], bets_settled=w["bets"]["settled"],
                    win_rate=w["bets"]["win_rate"], net=w["bets"]["net"], quiz_correct=w["quiz"]["correct"], rank=w["rank"])
    else:
        items, _ = await achievements.refresh(db, u["id"])
        stats = await db.achievement_stats(u["id"])
        data.update(coins=stats["coins"], streak=stats["streak"], best=stats["best_reaction"],
                    friends=stats["friends"], ach=sum(1 for i in items if i["earned"]), ach_total=len(items))
    png = await asyncio.to_thread(sharecard.render_safe, lang, kind, data)
    if png is None:
        return err("render_failed", 500)
    username = app.get(BOT_USERNAME, "")
    link = f"https://t.me/{username}?start=ref_{u['id']}" if username else ""
    last[u["id"]] = now
    await send(u["id"], sharecard.caption(lang, kind, data, link), lang, png)
    return ok({"sent": True})


# ---------- рейтинг ----------
async def api_leaderboard(request):
    app, u = request.app, request["user"]
    scope = request.query.get("scope", "global")
    board = request.query.get("board", "coins")
    if scope not in ("global", "friends") or board not in ("coins", "reaction", "quiz"):
        return err("bad_request")
    ids = None
    if scope == "friends":
        ids = list(await app[DB].friend_ids(u["id"])) + [u["id"]]
    rows = await app[DB].leaderboard(board, ids, 20)
    rank = await app[DB].user_rank(u["id"], board, ids)
    return ok({
        "rows": [
            {"rank": r["rank"], "name": r["name"], "value": r["value"], "me": r["id"] == u["id"]}
            for r in rows
        ],
        "me_rank": rank,
    })


def create_app(token, db, f1, bot_username="", send_photo=None, weather=None, notify_admin=None, send_user=None):
    app = web.Application(middlewares=[errors_mw, auth_mw], client_max_size=64 * 1024)
    app[TOKEN] = token
    app[DB] = db
    app[F1] = f1
    app[BOT_USERNAME] = bot_username
    app[REACTION_TOKENS] = {}
    app[SHARE_LAST] = {}
    app[WEATHER] = weather or WeatherClient()
    app[REPLAYS] = {}
    app[HISTORY_CACHE] = {}
    app[LIMIT_ANON] = RateLimiter(RATE_LIMIT_ANON, 60)
    app[LIMIT_READ] = RateLimiter(RATE_LIMIT_READ, 60)
    app[LIMIT_WRITE] = RateLimiter(RATE_LIMIT_WRITE, 60)
    if notify_admin is not None:
        app[NOTIFY_ADMIN] = notify_admin
    if send_user is not None:
        app[SEND_USER] = send_user
    if send_photo is not None:
        app[SEND_PHOTO] = send_photo
    app.on_response_prepare.append(no_cache)
    app.on_response_prepare.append(add_security_headers)

    r = app.router
    r.add_get("/", index)
    r.add_get("/healthz", health)
    r.add_get("/api/me", api_me)
    r.add_post("/api/settings", api_settings)
    r.add_post("/api/daily", api_daily)
    r.add_get("/api/favorite", api_favorite)
    r.add_get("/api/title", api_title)
    r.add_get("/api/progress", api_progress)
    r.add_get("/calendar.ics", calendar_ics)
    r.add_get("/api/calendar", api_calendar)
    r.add_get("/api/last", api_last)
    r.add_get("/api/qualifying", api_qualifying)
    r.add_get("/api/standings/drivers", api_standings_drivers)
    r.add_get("/api/standings/teams", api_standings_teams)
    r.add_get("/api/driver/{id}", api_driver)
    r.add_get("/api/team/{id}", api_team)
    r.add_get("/api/driver/{id}/totals", api_driver_totals)
    r.add_get("/api/photos", api_photos)
    r.add_get("/api/rounds", api_rounds)
    r.add_get("/api/results", api_results)
    r.add_get("/api/live", api_live)
    r.add_get("/api/markets", api_markets)
    r.add_post("/api/bets", api_bet)
    r.add_get("/api/bets/history", api_bet_history)
    r.add_post("/api/reaction/start", api_reaction_start)
    r.add_post("/api/reaction/finish", api_reaction_finish)
    r.add_get("/api/leaderboard", api_leaderboard)
    r.add_get("/api/compare", api_compare)
    r.add_get("/api/circuit", api_circuit)
    r.add_get("/api/weather", api_weather)
    r.add_get("/api/pitstops", api_pitstops)
    r.add_get("/api/season-pick", api_season_pick)
    r.add_post("/api/season-pick", api_season_pick_set)
    r.add_get("/api/achievements", api_achievements)
    r.add_get("/api/leagues", api_leagues)
    r.add_post("/api/leagues", api_league_create)
    r.add_post("/api/leagues/join", api_league_join)
    r.add_get("/api/leagues/{id}", api_league)
    r.add_post("/api/leagues/{id}/leave", api_league_leave)
    r.add_post("/api/share", api_share)
    r.add_post("/api/feedback", api_feedback)
    r.add_get("/api/quiz", api_quiz)
    r.add_post("/api/quiz/answer", api_quiz_answer)
    r.add_get("/api/history", api_history)
    r.add_post("/api/replay/new", api_replay_new)
    r.add_post("/api/replay/guess", api_replay_guess)
    r.add_get("/api/wrapped", api_wrapped)
    r.add_get("/api/fun", api_fun)
    r.add_get("/api/admin/stats", api_admin_stats)
    r.add_get("/api/admin/feedback", api_admin_feedback)
    r.add_post("/api/admin/feedback/{id}/read", api_admin_feedback_read)
    r.add_get("/api/admin/users", api_admin_users)
    r.add_get("/api/admin/log", api_admin_log)
    r.add_post("/api/admin/feedback/{id}/reply", api_admin_reply)
    r.add_post("/api/admin/broadcast", api_admin_broadcast)
    r.add_get("/api/admin/user", api_admin_user)
    r.add_post("/api/admin/grant", api_admin_grant)
    r.add_post("/api/admin/ban", api_admin_ban)
    r.add_static("/static/", WEBAPP_DIR, show_index=False)
    return app
