"""Безопасность: подпись initData, лимиты, заголовки, предложения. Запуск: python -m tests.test_security
Часть про API идёт, если установлен aiohttp."""
import asyncio
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from bot.db import Database
from bot.web import security
from bot.web.auth import MAX_AGE_SECONDS, validate_init_data

TOKEN = "123:TESTTOKEN"


def sign(user, auth_date=None, token=TOKEN, **extra):
    data = {"auth_date": str(int(auth_date or time.time())), "user": json.dumps(user), **extra}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


def test_init_data():
    good = sign({"id": 7, "first_name": "A"})
    assert validate_init_data(good, TOKEN)["id"] == 7
    assert validate_init_data(good, "999:OTHER") is None, "чужой токен"
    forged = good.replace('%22id%22%3A+7', '%22id%22%3A+8')
    assert forged != good and validate_init_data(forged, TOKEN) is None, "подмена id должна ломать подпись"
    assert validate_init_data(sign({"id": 7}, auth_date=time.time() - MAX_AGE_SECONDS - 60), TOKEN) is None
    assert validate_init_data("", TOKEN) is None and validate_init_data("hash=abc", TOKEN) is None
    assert validate_init_data("x" * 5000, TOKEN) is None
    assert validate_init_data(sign({"id": "not-int"}), TOKEN) is None


def test_rate_limiter():
    now = [0.0]
    rl = security.RateLimiter(3, 10, clock=lambda: now[0])
    assert [rl.allow("a") for _ in range(4)] == [True, True, True, False]
    assert rl.allow("b"), "ключи независимы"
    now[0] = 11
    assert rl.allow("a"), "окно сдвинулось"
    now[0] = 100
    rl.allow("zzz")
    assert "b" not in rl._hits, "забытые ключи вычищаются"


class FakeReq:
    def __init__(self, headers, remote="10.0.0.1"):
        self.headers, self.remote = headers, remote


def test_client_ip_and_headers():
    # клиент пытается подставить своё значение первым: берём то, что дописал прокси
    assert security.client_ip(FakeReq({"X-Forwarded-For": "6.6.6.6, 203.0.113.9"})) == "203.0.113.9"
    assert security.client_ip(FakeReq({})) == "10.0.0.1"
    csp = security.HEADERS["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "'unsafe-eval'" not in csp and "script-src 'self' https://telegram.org" in csp
    assert "frame-ancestors" in csp and security.HEADERS["X-Content-Type-Options"] == "nosniff"


async def test_feedback_db():
    db = Database(":memory:")
    await db.upsert_user(1, "U", None, "en")
    await db.upsert_user(2, "V", None, "en")
    for i in range(3):
        assert (await db.add_feedback(1, f"idea number {i}", 3))[0] == "ok"
    assert (await db.add_feedback(1, "one more idea", 3)) == ("limit", None)
    assert (await db.add_feedback(2, "other user idea", 3))[0] == "ok", "лимит у каждого свой"


async def test_api():
    try:
        from aiohttp.test_utils import TestClient, TestServer
        from bot.web import server
    except ImportError:
        print("api: aiohttp не установлен, пропуск")
        return
    sent = []

    async def notify(text):
        sent.append(text)

    class F1:
        pass
    db = Database(":memory:")
    client = TestClient(TestServer(server.create_app(TOKEN, db, F1(), "bot", notify_admin=notify)))
    await client.start_server()
    hdr = lambda uid=5, **kw: {"Authorization": "tma " + sign({"id": uid, "first_name": "<b>Eve</b>", **kw})}
    try:
        r = await client.get("/healthz")
        assert r.headers["X-Content-Type-Options"] == "nosniff" and "Content-Security-Policy" in r.headers
        assert (await client.get("/api/me")).status == 401, "без подписи доступа нет"
        assert (await client.get("/api/me", headers={"X-Dev-User": "1"})).status == 401, "DEV-заголовок не работает без DEV_MODE"
        assert (await client.get("/api/me", headers={"Authorization": "tma garbage"})).status == 401
        # предложения
        p = lambda body, uid=5: client.post("/api/feedback", json=body, headers=hdr(uid))
        assert (await p({"text": "short"})).status == 400
        assert (await p({"text": 123})).status == 400
        assert (await p({"text": "x" * 1001})).status == 400
        assert (await client.post("/api/feedback", data="not json", headers=hdr())).status == 400
        assert (await p({"text": "<script>alert(1)</script> add dark mode"})).status == 200
        assert "<script>" not in sent[0] and "&lt;script&gt;" in sent[0] and "&lt;b&gt;Eve" in sent[0], sent[0]
        assert (await p({"text": "second good idea"})).status == 200
        assert (await p({"text": "third good idea"})).status == 200
        assert (await p({"text": "fourth good idea"})).status == 429
        # лимит запросов на пользователя
        codes = [(await client.post("/api/settings", json={}, headers=hdr(9))).status for _ in range(40)]
        assert 429 in codes and codes[0] == 200, codes
        assert (await client.get("/api/me", headers=hdr(10))).status == 200, "лимит одного не мешает другому"
        # огромное тело отклоняется
        assert (await client.post("/api/feedback", data=b"{" + b"1" * 200000, headers=hdr(11))).status == 413
    finally:
        await client.close()


def main():
    test_init_data(); print("init data ok")
    test_rate_limiter(); print("rate limiter ok")
    test_client_ip_and_headers(); print("headers ok")
    asyncio.run(test_feedback_db()); print("feedback db ok")
    asyncio.run(test_api()); print("api ok")
    print("ALL OK")


if __name__ == "__main__":
    main()
