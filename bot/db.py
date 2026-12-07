"""Хранилище: SQLite локально, Postgres (Neon и т.п.), если задан DATABASE_URL.

Вся логика одна на оба движка: _Store работает через маленький адаптер _Tx.
Бот запускается одним процессом, поэтому последовательность операций
гарантирует замок threading.RLock (отдельные блокировки строк не нужны).
"""
import asyncio
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from bot.config import (
    DAILY_BONUS,
    DAILY_STREAK_STEP,
    DEFAULT_LANG,
    LEAGUE_NAME_MAX,
    MAX_LEAGUE_MEMBERS,
    MAX_LEAGUES_PER_USER,
    START_COINS,
)

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users(
        id BIGINT PRIMARY KEY,
        name TEXT NOT NULL DEFAULT '',
        username TEXT,
        lang TEXT NOT NULL DEFAULT 'en',
        tz TEXT,
        notify INTEGER NOT NULL DEFAULT 1,
        coins BIGINT NOT NULL DEFAULT 1000,
        last_daily TEXT,
        streak INTEGER NOT NULL DEFAULT 0,
        best_reaction INTEGER,
        fav_driver TEXT,
        fav_team TEXT,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS friends(
        a BIGINT NOT NULL, b BIGINT NOT NULL, PRIMARY KEY(a, b))""",
    """CREATE TABLE IF NOT EXISTS bets(
        id {BIGID},
        user_id BIGINT NOT NULL,
        season TEXT NOT NULL,
        round INTEGER NOT NULL,
        race_name TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL,
        pick TEXT NOT NULL,
        ref TEXT NOT NULL DEFAULT '',
        opponent TEXT NOT NULL DEFAULT '',
        stake INTEGER NOT NULL,
        odds DOUBLE PRECISION NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        payout INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        UNIQUE(user_id, season, round, kind, ref))""",
    "CREATE INDEX IF NOT EXISTS idx_bets_open ON bets(status, season, round)",
    "CREATE TABLE IF NOT EXISTS sent(key TEXT PRIMARY KEY)",
    """CREATE TABLE IF NOT EXISTS reaction_plays(
        user_id BIGINT NOT NULL, day TEXT NOT NULL, plays INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(user_id, day))""",
    """CREATE TABLE IF NOT EXISTS leagues(
        id {BIGID},
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        owner BIGINT NOT NULL,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS league_members(
        league_id BIGINT NOT NULL, user_id BIGINT NOT NULL, joined_at TEXT NOT NULL,
        PRIMARY KEY(league_id, user_id))""",
    "CREATE INDEX IF NOT EXISTS idx_league_members_user ON league_members(user_id)",
    """CREATE TABLE IF NOT EXISTS season_picks(
        user_id BIGINT NOT NULL, season TEXT NOT NULL, kind TEXT NOT NULL, pick TEXT NOT NULL,
        reward INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL,
        PRIMARY KEY(user_id, season, kind))""",
    """CREATE TABLE IF NOT EXISTS feedback(
        id {BIGID}, user_id BIGINT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback(user_id, id)",
    """CREATE TABLE IF NOT EXISTS quiz_days(
        day TEXT PRIMARY KEY, data TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS quiz_answers(
        user_id BIGINT NOT NULL, day TEXT NOT NULL, idx INTEGER NOT NULL, choice INTEGER NOT NULL,
        correct INTEGER NOT NULL, reward INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
        PRIMARY KEY(user_id, day, idx))""",
    "CREATE INDEX IF NOT EXISTS idx_quiz_user ON quiz_answers(user_id, correct)",
    """CREATE TABLE IF NOT EXISTS replay_plays(
        id {BIGID}, user_id BIGINT NOT NULL, day TEXT NOT NULL, season TEXT NOT NULL, round INTEGER NOT NULL,
        points INTEGER NOT NULL, exact INTEGER NOT NULL, created_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_replay_user ON replay_plays(user_id, day)",
    """CREATE TABLE IF NOT EXISTS admin_log(
        id {BIGID}, admin_id BIGINT NOT NULL, action TEXT NOT NULL, target TEXT, detail TEXT, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS achievements(
        user_id BIGINT NOT NULL, key TEXT NOT NULL, earned_at TEXT NOT NULL,
        PRIMARY KEY(user_id, key))""",
]
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без похожих символов: 0/O, 1/I

MIGRATE_COLUMNS = ("fav_driver", "fav_team")  # колонки, добавленные после первого релиза
# (таблица, колонка, тип): добавляются к уже существующей базе при запуске
MIGRATE_MORE = (
    ("users", "n_remind", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "n_results", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "n_fav", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "n_bets", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "banned", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "last_seen", "TEXT"),
    ("feedback", "status", "TEXT NOT NULL DEFAULT 'new'"),
)
NOTIFY_KINDS = {"remind": "n_remind", "results": "n_results", "fav": "n_fav", "bets": "n_bets"}
RU_LIKE = {"ru", "uk", "be", "kk", "ky", "tg", "hy", "az"}  # uz теперь отдельный язык


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _today():
    return datetime.now(timezone.utc).date().isoformat()


class _Abort(Exception):
    """Откат транзакции с кодом результата."""

    def __init__(self, code):
        self.code = code


class _Tx:
    """Единый интерфейс запросов: ? в SQL превращается в %s для Postgres."""

    def __init__(self, conn, pg):
        self.conn, self.pg = conn, pg

    def _exec(self, sql, args):
        return self.conn.execute(sql.replace("?", "%s") if self.pg else sql, tuple(args))

    def run(self, sql, args=()):
        return self._exec(sql, args).rowcount

    def one(self, sql, args=()):
        row = self._exec(sql, args).fetchone()
        return dict(row) if row else None

    def all(self, sql, args=()):
        return [dict(r) for r in self._exec(sql, args).fetchall()]


class _Sqlite:
    def __init__(self, path):
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        for stmt in SCHEMA:
            self.conn.execute(stmt.replace("{BIGID}", "INTEGER PRIMARY KEY AUTOINCREMENT"))
        have = {row[1] for row in self.conn.execute("PRAGMA table_info(users)")}
        for col in MIGRATE_COLUMNS:
            if col not in have:
                self.conn.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
        for table, col, kind in MIGRATE_MORE:
            if col not in {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})")}:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
        self.conn.commit()

    @contextmanager
    def tx(self):
        with self.lock, self.conn:
            yield _Tx(self.conn, False)

    def close(self):
        with self.lock:
            self.conn.close()


class _Postgres:
    def __init__(self, url):
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self.lock = threading.RLock()
        # min_size=0 и max_idle: не держим соединения открытыми, чтобы бесплатная
        # база могла засыпать; prepare_threshold=None нужен для пулера (PgBouncer).
        self.pool = ConnectionPool(
            url, min_size=0, max_size=4, max_idle=120, timeout=30, open=True,
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
            check=ConnectionPool.check_connection,
        )
        with self.tx() as c:
            for stmt in SCHEMA:
                c.run(stmt.replace("{BIGID}", "BIGSERIAL PRIMARY KEY"))
            for col in MIGRATE_COLUMNS:
                c.run(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col} TEXT")
            for table, col, kind in MIGRATE_MORE:
                c.run(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {kind}")

    @contextmanager
    def tx(self):
        with self.lock, self.pool.connection() as conn:
            yield _Tx(conn, True)

    def close(self):
        self.pool.close()


def _backend(target):
    if str(target).startswith(("postgres://", "postgresql://")):
        return _Postgres(target)
    return _Sqlite(target)


class _Store:
    def __init__(self, target):
        self._db = _backend(target)

    def close(self):
        self._db.close()

    # ---------- users ----------
    def upsert_user(self, user_id, name, username, language_code):
        name = (name or "").strip()[:64] or "Racer"
        with self._db.tx() as c:
            row = c.one("SELECT * FROM users WHERE id=?", (user_id,))
            if row is None:
                code = (language_code or "").split("-")[0]
                lang = "uz" if code == "uz" else ("ru" if code in RU_LIKE else DEFAULT_LANG)
                c.run(
                    "INSERT INTO users(id,name,username,lang,coins,created_at) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT DO NOTHING",
                    (user_id, name, username, lang, START_COINS, _now()),
                )
            elif row["name"] != name or row["username"] != username:
                c.run("UPDATE users SET name=?, username=? WHERE id=?", (name, username, user_id))
            seen = row["last_seen"] if row else None
            if seen is None or seen < (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat():
                c.run("UPDATE users SET last_seen=? WHERE id=?", (_now(), user_id))
            return c.one("SELECT * FROM users WHERE id=?", (user_id,))

    def get_user(self, user_id):
        with self._db.tx() as c:
            return c.one("SELECT * FROM users WHERE id=?", (user_id,))

    def set_lang(self, user_id, lang):
        with self._db.tx() as c:
            c.run("UPDATE users SET lang=? WHERE id=?", (lang, user_id))

    def set_tz(self, user_id, tz):
        with self._db.tx() as c:
            c.run("UPDATE users SET tz=? WHERE id=?", (tz, user_id))

    def set_favorite(self, user_id, field, value):
        if field not in MIGRATE_COLUMNS:
            raise ValueError(field)
        with self._db.tx() as c:
            c.run(f"UPDATE users SET {field}=? WHERE id=?", (value or None, user_id))

    def favorite_fans(self):
        """Болельщики с включёнными уведомлениями: кто какого пилота выбрал."""
        with self._db.tx() as c:
            return c.all("SELECT id, lang, tz, fav_driver FROM users WHERE notify=1 AND banned=0 AND n_fav=1 AND fav_driver IS NOT NULL")

    def set_notify(self, user_id, value):
        with self._db.tx() as c:
            c.run("UPDATE users SET notify=? WHERE id=?", (1 if value else 0, user_id))

    def notify_users(self, kind=None):
        """Кому слать: общий выключатель, бан и (если указан) отдельный выключатель этого вида сообщений."""
        extra = f" AND {NOTIFY_KINDS[kind]}=1" if kind else ""
        with self._db.tx() as c:
            return c.all(f"SELECT id, lang, tz FROM users WHERE notify=1 AND banned=0{extra}")

    def set_notif(self, user_id, kind, value):
        with self._db.tx() as c:
            c.run(f"UPDATE users SET {NOTIFY_KINDS[kind]}=? WHERE id=?", (1 if value else 0, user_id))

    # ---------- админка ----------
    def stats(self):
        now = datetime.now(timezone.utc)
        day, week = (now - timedelta(days=1)).isoformat(), (now - timedelta(days=7)).isoformat()
        with self._db.tx() as c:
            n = lambda sql, *a: c.one(sql, a)["n"]
            return {
                "users": n("SELECT COUNT(*) AS n FROM users"),
                "new_24h": n("SELECT COUNT(*) AS n FROM users WHERE created_at>?", day),
                "new_7d": n("SELECT COUNT(*) AS n FROM users WHERE created_at>?", week),
                "active_24h": n("SELECT COUNT(*) AS n FROM users WHERE last_seen>?", day),
                "active_7d": n("SELECT COUNT(*) AS n FROM users WHERE last_seen>?", week),
                "notify_on": n("SELECT COUNT(*) AS n FROM users WHERE notify=1 AND banned=0"),
                "banned": n("SELECT COUNT(*) AS n FROM users WHERE banned=1"),
                "langs": {r["lang"]: r["n"] for r in c.all("SELECT lang, COUNT(*) AS n FROM users GROUP BY lang")},
                "bets": n("SELECT COUNT(*) AS n FROM bets"),
                "bets_open": n("SELECT COUNT(*) AS n FROM bets WHERE status='open'"),
                "leagues": n("SELECT COUNT(*) AS n FROM leagues"),
                "season_picks": n("SELECT COUNT(*) AS n FROM season_picks"),
                "feedback_new": n("SELECT COUNT(*) AS n FROM feedback WHERE status='new'"),
                "feedback": n("SELECT COUNT(*) AS n FROM feedback"),
            }

    def signups_series(self, days=14):
        """Новые пользователи по дням (UTC), от старых к новым, пропуски заполнены нулями."""
        today = datetime.now(timezone.utc).date()
        first = today - timedelta(days=days - 1)
        with self._db.tx() as c:
            rows = c.all("SELECT SUBSTR(created_at,1,10) AS d, COUNT(*) AS n FROM users WHERE created_at>=? GROUP BY d",
                         (first.isoformat(),))
        got = {r["d"]: r["n"] for r in rows}
        return [{"day": (first + timedelta(days=i)).isoformat(), "n": got.get((first + timedelta(days=i)).isoformat(), 0)}
                for i in range(days)]

    def list_users(self, sort="new", limit=15):
        order = {"new": "created_at DESC", "coins": "coins DESC", "active": "COALESCE(last_seen,'') DESC"}[sort]
        with self._db.tx() as c:
            return c.all(f"SELECT * FROM users ORDER BY {order}, id DESC LIMIT ?", (limit,))

    def find_user(self, query):
        """Пользователь по Telegram ID или @username."""
        q = str(query or "").strip().lstrip("@")
        with self._db.tx() as c:
            if q.lstrip("-").isdigit():
                return c.one("SELECT * FROM users WHERE id=?", (int(q),))
            return c.one("SELECT * FROM users WHERE LOWER(username)=?", (q.lower(),)) if q else None

    def grant_coins(self, user_id, delta):
        """Монеты не уходят ниже нуля. -> новый баланс или None, если пользователя нет."""
        with self._db.tx() as c:
            if c.one("SELECT id FROM users WHERE id=?", (user_id,)) is None:
                return None
            c.run("UPDATE users SET coins = CASE WHEN coins + ? < 0 THEN 0 ELSE coins + ? END WHERE id=?",
                  (delta, delta, user_id))
            return c.one("SELECT coins FROM users WHERE id=?", (user_id,))["coins"]

    def set_banned(self, user_id, banned):
        with self._db.tx() as c:
            n = c.run("UPDATE users SET banned=? WHERE id=?", (1 if banned else 0, user_id))
            return n == 1

    def list_feedback(self, status=None, limit=20):
        with self._db.tx() as c:
            where, args = ("WHERE f.status=?", (status, limit)) if status else ("", (limit,))
            return c.all(
                "SELECT f.id, f.user_id, f.text, f.status, f.created_at, u.name, u.username FROM feedback f "
                f"LEFT JOIN users u ON u.id=f.user_id {where} ORDER BY f.id DESC LIMIT ?", args)

    def get_feedback(self, fid):
        with self._db.tx() as c:
            return c.one("SELECT * FROM feedback WHERE id=?", (int(fid),))

    def set_feedback_status(self, fid, status):
        with self._db.tx() as c:
            return c.run("UPDATE feedback SET status=? WHERE id=?", (status, int(fid))) == 1

    def log_admin(self, admin_id, action, target="", detail=""):
        with self._db.tx() as c:
            c.run("INSERT INTO admin_log(admin_id,action,target,detail,created_at) VALUES(?,?,?,?,?)",
                  (admin_id, action, str(target)[:64], str(detail)[:500], _now()))

    def recent_admin_log(self, limit=15):
        with self._db.tx() as c:
            return c.all("SELECT * FROM admin_log ORDER BY id DESC LIMIT ?", (limit,))

    def add_coins(self, user_id, delta):
        with self._db.tx() as c:
            c.run("UPDATE users SET coins = coins + ? WHERE id=?", (delta, user_id))
            return c.one("SELECT coins FROM users WHERE id=?", (user_id,))["coins"]

    # ---------- daily bonus ----------
    def claim_daily(self, user_id, today=None):
        today = today or _today()
        with self._db.tx() as c:
            u = c.one("SELECT * FROM users WHERE id=?", (user_id,))
            if u is None or u["last_daily"] == today:
                return None
            yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
            streak = u["streak"] + 1 if u["last_daily"] == yesterday else 1
            bonus = DAILY_BONUS + min(streak - 1, 6) * DAILY_STREAK_STEP
            c.run(
                "UPDATE users SET coins=coins+?, streak=?, last_daily=? WHERE id=?",
                (bonus, streak, today, user_id),
            )
            coins = c.one("SELECT coins FROM users WHERE id=?", (user_id,))["coins"]
            return {"bonus": bonus, "streak": streak, "coins": coins}

    # ---------- friends ----------
    def add_friends(self, a, b):
        """True, если дружба новая."""
        if a == b:
            return False
        with self._db.tx() as c:
            if c.one("SELECT 1 AS x FROM friends WHERE a=? AND b=?", (a, b)):
                return False
            c.run("INSERT INTO friends(a,b) VALUES(?,?) ON CONFLICT DO NOTHING", (a, b))
            c.run("INSERT INTO friends(a,b) VALUES(?,?) ON CONFLICT DO NOTHING", (b, a))
            return True

    def friend_ids(self, user_id):
        with self._db.tx() as c:
            return [r["b"] for r in c.all("SELECT b FROM friends WHERE a=?", (user_id,))]

    # ---------- bets ----------
    def place_bet(self, user_id, season, rnd, race_name, kind, pick, ref, opponent, stake, odds):
        """-> ('ok', coins_left) | ('no_funds', None) | ('duplicate', None)"""
        try:
            with self._db.tx() as c:
                n = c.run(
                    "INSERT INTO bets(user_id,season,round,race_name,kind,pick,ref,opponent,"
                    "stake,odds,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (user_id, str(season), int(rnd), race_name, kind, pick, ref, opponent,
                     stake, odds, _now()),
                )
                if n != 1:
                    raise _Abort("duplicate")
                n = c.run(
                    "UPDATE users SET coins=coins-? WHERE id=? AND coins>=?", (stake, user_id, stake)
                )
                if n != 1:
                    raise _Abort("no_funds")  # откат: ставка не сохранится
                return "ok", c.one("SELECT coins FROM users WHERE id=?", (user_id,))["coins"]
        except _Abort as e:
            return e.code, None

    def user_bets(self, user_id, limit=40, season=None, rnd=None):
        with self._db.tx() as c:
            if season is not None:
                return c.all(
                    "SELECT * FROM bets WHERE user_id=? AND season=? AND round=? ORDER BY id DESC",
                    (user_id, str(season), int(rnd)),
                )
            return c.all("SELECT * FROM bets WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))

    def open_rounds(self):
        with self._db.tx() as c:
            return c.all(
                "SELECT DISTINCT season, round FROM bets WHERE status='open' ORDER BY season, round"
            )

    def open_bets(self, season, rnd):
        with self._db.tx() as c:
            return c.all(
                "SELECT * FROM bets WHERE status='open' AND season=? AND round=?",
                (str(season), int(rnd)),
            )

    def settle_bet(self, bet_id, status, payout):
        """Идемпотентно: True только при первом закрытии ставки."""
        with self._db.tx() as c:
            if c.run(
                "UPDATE bets SET status=?, payout=? WHERE id=? AND status='open'",
                (status, payout, bet_id),
            ) != 1:
                return False
            if payout:
                uid = c.one("SELECT user_id FROM bets WHERE id=?", (bet_id,))["user_id"]
                c.run("UPDATE users SET coins=coins+? WHERE id=?", (payout, uid))
            return True

    # ---------- уведомления ----------
    def was_sent(self, key):
        with self._db.tx() as c:
            return c.one("SELECT 1 AS x FROM sent WHERE key=?", (key,)) is not None

    def mark_sent(self, key):
        with self._db.tx() as c:
            c.run("INSERT INTO sent(key) VALUES(?) ON CONFLICT DO NOTHING", (key,))

    # ---------- реакция ----------
    def record_reaction(self, user_id, ms, reward, cap, day=None):
        day = day or _today()
        with self._db.tx() as c:
            row = c.one("SELECT plays FROM reaction_plays WHERE user_id=? AND day=?", (user_id, day))
            plays = row["plays"] if row else 0
            rewarded = plays < cap
            if rewarded:
                c.run(
                    "INSERT INTO reaction_plays(user_id,day,plays) VALUES(?,?,1) "
                    "ON CONFLICT(user_id,day) DO UPDATE SET plays=reaction_plays.plays+1",
                    (user_id, day),
                )
                plays += 1
                c.run("UPDATE users SET coins=coins+? WHERE id=?", (reward, user_id))
            c.run(
                "UPDATE users SET best_reaction=? WHERE id=? AND (best_reaction IS NULL OR best_reaction>?)",
                (ms, user_id, ms),
            )
            u = c.one("SELECT coins, best_reaction FROM users WHERE id=?", (user_id,))
            return {
                "rewarded": rewarded,
                "reward": reward if rewarded else 0,
                "coins": u["coins"],
                "best": u["best_reaction"],
                "plays_left": max(cap - plays, 0),
            }

    def reaction_plays_left(self, user_id, cap, day=None):
        day = day or _today()
        with self._db.tx() as c:
            row = c.one("SELECT plays FROM reaction_plays WHERE user_id=? AND day=?", (user_id, day))
            return max(cap - (row["plays"] if row else 0), 0)

    # ---------- лиги ----------
    @staticmethod
    def _league_row(c, league_id, user_id=None):
        row = c.one(
            "SELECT l.id, l.code, l.name, l.owner, "
            "(SELECT COUNT(*) FROM league_members m WHERE m.league_id=l.id) AS members "
            "FROM leagues l WHERE l.id=?", (league_id,),
        )
        if row and user_id is not None:
            row["is_owner"] = row["owner"] == user_id
        return row

    def create_league(self, owner, name):
        """-> ('ok', league) | ('bad_name', None) | ('limit', None)"""
        name = " ".join((name or "").split())[:LEAGUE_NAME_MAX]
        if not name:
            return "bad_name", None
        with self._db.tx() as c:
            n = c.one("SELECT COUNT(*) AS n FROM league_members WHERE user_id=?", (owner,))["n"]
            if n >= MAX_LEAGUES_PER_USER:
                return "limit", None
            for _ in range(8):
                code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
                if c.run(
                    "INSERT INTO leagues(code,name,owner,created_at) VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                    (code, name, owner, _now()),
                ) == 1:
                    lid = c.one("SELECT id FROM leagues WHERE code=?", (code,))["id"]
                    c.run("INSERT INTO league_members(league_id,user_id,joined_at) VALUES(?,?,?)",
                          (lid, owner, _now()))
                    return "ok", self._league_row(c, lid, owner)
            return "bad_name", None  # коды не нашлись: практически невозможно

    def join_league(self, user_id, code):
        """-> ('ok'|'already', league) | ('not_found'|'full'|'limit', None)"""
        code = "".join(ch for ch in (code or "").upper() if ch.isalnum())[:12]
        if not code:
            return "not_found", None
        with self._db.tx() as c:
            lg = c.one("SELECT id FROM leagues WHERE code=?", (code,))
            if lg is None:
                return "not_found", None
            lid = lg["id"]
            if c.one("SELECT 1 AS x FROM league_members WHERE league_id=? AND user_id=?", (lid, user_id)):
                return "already", self._league_row(c, lid, user_id)
            if c.one("SELECT COUNT(*) AS n FROM league_members WHERE league_id=?", (lid,))["n"] >= MAX_LEAGUE_MEMBERS:
                return "full", None
            if c.one("SELECT COUNT(*) AS n FROM league_members WHERE user_id=?", (user_id,))["n"] >= MAX_LEAGUES_PER_USER:
                return "limit", None
            c.run("INSERT INTO league_members(league_id,user_id,joined_at) VALUES(?,?,?)", (lid, user_id, _now()))
            return "ok", self._league_row(c, lid, user_id)

    def leave_league(self, user_id, league_id):
        """True, если пользователь состоял в лиге. Владелец уходит: роль переходит самому раннему участнику."""
        with self._db.tx() as c:
            if c.run("DELETE FROM league_members WHERE league_id=? AND user_id=?", (league_id, user_id)) != 1:
                return False
            rest = c.all(
                "SELECT user_id FROM league_members WHERE league_id=? ORDER BY joined_at, user_id", (league_id,)
            )
            if not rest:
                c.run("DELETE FROM leagues WHERE id=?", (league_id,))
            else:
                c.run("UPDATE leagues SET owner=? WHERE id=? AND owner=?", (rest[0]["user_id"], league_id, user_id))
            return True

    def user_leagues(self, user_id):
        with self._db.tx() as c:
            ids = [r["league_id"] for r in c.all(
                "SELECT league_id FROM league_members WHERE user_id=? ORDER BY joined_at", (user_id,))]
            return [self._league_row(c, i, user_id) for i in ids]

    def get_league(self, league_id, user_id):
        """Лига, если пользователь в ней состоит, иначе None."""
        with self._db.tx() as c:
            if not c.one("SELECT 1 AS x FROM league_members WHERE league_id=? AND user_id=?", (league_id, user_id)):
                return None
            return self._league_row(c, league_id, user_id)

    def league_member_ids(self, league_id):
        with self._db.tx() as c:
            return [r["user_id"] for r in c.all("SELECT user_id FROM league_members WHERE league_id=?", (league_id,))]

    # ---------- прогнозы на сезон (без ставки: только награда за верный ответ) ----------
    def add_feedback(self, user_id, text, per_day):
        """-> ('ok', id) | ('limit', None). Лимит считается за последние сутки."""
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        with self._db.tx() as c:
            n = c.one("SELECT COUNT(*) AS n FROM feedback WHERE user_id=? AND created_at>?", (user_id, since))["n"]
            if n >= per_day:
                return "limit", None
            c.run("INSERT INTO feedback(user_id,text,created_at) VALUES(?,?,?)", (user_id, text, _now()))
            return "ok", c.one("SELECT MAX(id) AS id FROM feedback WHERE user_id=?", (user_id,))["id"]

    # ---------- викторина ----------
    def quiz_day(self, day):
        with self._db.tx() as c:
            row = c.one("SELECT data FROM quiz_days WHERE day=?", (day,))
            return row["data"] if row else None

    def save_quiz_day(self, day, data):
        """Первый записавший выигрывает: набор дня у всех один. -> сохранённый текст."""
        with self._db.tx() as c:
            c.run("INSERT INTO quiz_days(day,data) VALUES(?,?) ON CONFLICT DO NOTHING", (day, data))
            return c.one("SELECT data FROM quiz_days WHERE day=?", (day,))["data"]

    def quiz_answers(self, user_id, day):
        with self._db.tx() as c:
            return {r["idx"]: r for r in c.all(
                "SELECT idx, choice, correct, reward FROM quiz_answers WHERE user_id=? AND day=?", (user_id, day))}

    def record_quiz_answer(self, user_id, day, idx, choice, correct, reward):
        """-> ('ok', coins) | ('duplicate', None). Монеты и ответ пишутся одной транзакцией."""
        pay = reward if correct else 0
        with self._db.tx() as c:
            n = c.run("INSERT INTO quiz_answers(user_id,day,idx,choice,correct,reward,created_at) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT DO NOTHING", (user_id, day, idx, choice, 1 if correct else 0, pay, _now()))
            if n != 1:
                return "duplicate", None
            if pay:
                c.run("UPDATE users SET coins=coins+? WHERE id=?", (pay, user_id))
            return "ok", c.one("SELECT coins FROM users WHERE id=?", (user_id,))["coins"]

    def quiz_totals(self, user_id):
        with self._db.tx() as c:
            r = c.one("SELECT COUNT(*) AS n, COALESCE(SUM(correct),0) AS ok FROM quiz_answers WHERE user_id=?", (user_id,))
            return {"answered": r["n"], "correct": int(r["ok"])}

    # ---------- повторы гонок ----------
    def replay_today(self, user_id, day):
        with self._db.tx() as c:
            return c.one("SELECT COUNT(*) AS n FROM replay_plays WHERE user_id=? AND day=?", (user_id, day))["n"]

    def record_replay(self, user_id, day, season, rnd, points, exact):
        with self._db.tx() as c:
            c.run("INSERT INTO replay_plays(user_id,day,season,round,points,exact,created_at) VALUES(?,?,?,?,?,?,?)",
                  (user_id, day, str(season), int(rnd), points, exact, _now()))

    def replay_totals(self, user_id):
        with self._db.tx() as c:
            r = c.one("SELECT COUNT(*) AS n, COALESCE(SUM(points),0) AS pts, COALESCE(MAX(exact),0) AS best "
                      "FROM replay_plays WHERE user_id=?", (user_id,))
            return {"plays": r["n"], "points": int(r["pts"]), "best_exact": int(r["best"])}

    # ---------- итоги сезона ----------
    def wrapped_stats(self, user_id, season):
        with self._db.tx() as c:
            u = c.one("SELECT * FROM users WHERE id=?", (user_id,))
            if u is None:
                return None
            bets = c.all("SELECT kind, pick, stake, payout, status FROM bets WHERE user_id=? AND season=?", (user_id, str(season)))
            return {"user": u, "bets": bets,
                    "achievements": c.one("SELECT COUNT(*) AS n FROM achievements WHERE user_id=?", (user_id,))["n"],
                    "pick": c.all("SELECT kind, pick, status, reward FROM season_picks WHERE user_id=? AND season=?",
                                  (user_id, str(season))),
                    "coins_rank": c.one("SELECT COUNT(*) AS n FROM users WHERE coins>? AND banned=0", (u["coins"],))["n"] + 1,
                    "players": c.one("SELECT COUNT(*) AS n FROM users WHERE banned=0")["n"]}

    def place_season_pick(self, user_id, season, kind, pick, reward):
        """-> 'ok' | 'duplicate'"""
        with self._db.tx() as c:
            n = c.run(
                "INSERT INTO season_picks(user_id,season,kind,pick,reward,created_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT DO NOTHING", (user_id, str(season), kind, pick, int(reward), _now()),
            )
            return "ok" if n == 1 else "duplicate"

    def user_season_pick(self, user_id, season, kind):
        with self._db.tx() as c:
            return c.one("SELECT * FROM season_picks WHERE user_id=? AND season=? AND kind=?",
                         (user_id, str(season), kind))

    def open_season_picks(self, season):
        with self._db.tx() as c:
            return c.all("SELECT * FROM season_picks WHERE season=? AND status='open'", (str(season),))

    def settle_season_pick(self, user_id, season, kind, won):
        """Идемпотентно: True только при первом закрытии. Верный прогноз приносит награду."""
        with self._db.tx() as c:
            row = c.one("SELECT reward FROM season_picks WHERE user_id=? AND season=? AND kind=? AND status='open'",
                        (user_id, str(season), kind))
            if row is None:
                return False
            c.run("UPDATE season_picks SET status=? WHERE user_id=? AND season=? AND kind=? AND status='open'",
                  ("won" if won else "lost", user_id, str(season), kind))
            if won:
                c.run("UPDATE users SET coins=coins+? WHERE id=?", (row["reward"], user_id))
            return True

    # ---------- достижения ----------
    def achievement_stats(self, user_id):
        with self._db.tx() as c:
            u = c.one("SELECT coins, streak, best_reaction FROM users WHERE id=?", (user_id,))
            if u is None:
                return None
            n = lambda sql: c.one(sql, (user_id,))["n"]  # noqa: E731
            return {
                "bets": n("SELECT COUNT(*) AS n FROM bets WHERE user_id=?"),
                "wins": n("SELECT COUNT(*) AS n FROM bets WHERE user_id=? AND status='won'"),
                "streak": u["streak"],
                "best_reaction": u["best_reaction"],
                "coins": u["coins"],
                "friends": n("SELECT COUNT(*) AS n FROM friends WHERE a=?"),
                "leagues": n("SELECT COUNT(*) AS n FROM league_members WHERE user_id=?"),
                "quiz_correct": n("SELECT COUNT(*) AS n FROM quiz_answers WHERE user_id=? AND correct=1"),
                "quiz_perfect": n("SELECT COUNT(*) AS n FROM (SELECT day FROM quiz_answers WHERE user_id=? "
                                  "GROUP BY day HAVING SUM(correct)>=3) t"),
                "replay_perfect": n("SELECT COUNT(*) AS n FROM replay_plays WHERE user_id=? AND exact>=3"),
            }

    def earned_achievements(self, user_id):
        with self._db.tx() as c:
            return {r["key"]: r["earned_at"] for r in c.all(
                "SELECT key, earned_at FROM achievements WHERE user_id=?", (user_id,))}

    def grant_achievements(self, user_id, keys):
        """Записывает достижения и возвращает те, что получены впервые."""
        fresh = []
        with self._db.tx() as c:
            for key in keys:
                if c.run("INSERT INTO achievements(user_id,key,earned_at) VALUES(?,?,?) ON CONFLICT DO NOTHING",
                         (user_id, key, _now())) == 1:
                    fresh.append(key)
        return fresh

    def get_bet(self, user_id, bet_id):
        with self._db.tx() as c:
            return c.one("SELECT * FROM bets WHERE id=? AND user_id=?", (bet_id, user_id))

    # ---------- рейтинги ----------
    def _quiz_board(self, ids, limit):
        sql = ("SELECT u.id, u.name, u.username, COUNT(*) AS value FROM quiz_answers q JOIN users u ON u.id=q.user_id "
               "WHERE q.correct=1 AND u.banned=0")
        args = []
        if ids is not None:
            if not ids:
                return []
            sql += f" AND u.id IN ({','.join('?' * len(ids))})"
            args += list(ids)
        sql += " GROUP BY u.id, u.name, u.username ORDER BY value DESC, u.id LIMIT ?"
        with self._db.tx() as c:
            rows = c.all(sql, args + [limit])
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        return rows

    def leaderboard(self, board, ids=None, limit=20):
        if board == "quiz":
            return self._quiz_board(ids, limit)
        col, order, cond = (
            ("coins", "DESC", "1=1") if board == "coins"
            else ("best_reaction", "ASC", "best_reaction IS NOT NULL")
        )
        sql = f"SELECT id, name, username, {col} AS value FROM users WHERE {cond}"
        args = []
        if ids is not None:
            if not ids:
                return []
            sql += f" AND id IN ({','.join('?' * len(ids))})"
            args += list(ids)
        sql += f" ORDER BY {col} {order}, id LIMIT ?"
        args.append(limit)
        with self._db.tx() as c:
            rows = c.all(sql, args)
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        return rows

    def user_rank(self, user_id, board, ids=None):
        """Место пользователя в рейтинге (или None, если его там нет)."""
        with self._db.tx() as c:
            u = c.one("SELECT coins, best_reaction FROM users WHERE id=?", (user_id,))
            if u is None:
                return None
            if board == "quiz":
                mine = c.one("SELECT COUNT(*) AS n FROM quiz_answers WHERE user_id=? AND correct=1", (user_id,))["n"]
                if not mine:
                    return None
                sql = ("SELECT COUNT(*) AS n FROM (SELECT user_id FROM quiz_answers WHERE correct=1"
                       + (f" AND user_id IN ({','.join('?' * len(ids))})" if ids is not None else "")
                       + " GROUP BY user_id HAVING COUNT(*) > ?) t")
                return c.one(sql, [*(list(ids) if ids is not None else []), mine])["n"] + 1
            if board == "coins":
                value, cmp, cond, col = u["coins"], ">", "1=1", "coins"
            else:
                if u["best_reaction"] is None:
                    return None
                value, cmp, cond, col = u["best_reaction"], "<", "best_reaction IS NOT NULL", "best_reaction"
            sql = f"SELECT COUNT(*) AS n FROM users WHERE {cond} AND {col} {cmp} ?"
            args = [value]
            if ids is not None:
                sql += f" AND id IN ({','.join('?' * len(ids))})"
                args += list(ids)
            return c.one(sql, args)["n"] + 1


class Database:
    """Async-обёртка: await db.get_user(1) выполняется в потоке."""

    def __init__(self, target):
        self._store = _Store(target)

    def __getattr__(self, name):
        attr = getattr(self._store, name)
        if not callable(attr):
            return attr

        async def runner(*args, **kwargs):
            return await asyncio.to_thread(attr, *args, **kwargs)

        return runner
