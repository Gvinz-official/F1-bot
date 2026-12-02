"""Защита веб-части: лимиты запросов и заголовки безопасности."""
import time
from collections import deque

# Telegram открывает мини-приложение во фрейме на этих доменах
CSP = (
    "default-src 'none'; "
    "script-src 'self' https://telegram.org; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; object-src 'none'; "
    "frame-ancestors 'self' https://web.telegram.org https://webk.telegram.org https://webz.telegram.org https://*.telegram.org"
)
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class RateLimiter:
    """Скользящее окно: не больше `limit` событий за `window` секунд на ключ."""

    def __init__(self, limit, window, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._hits = {}
        self._swept = clock()

    def allow(self, key):
        now = self.clock()
        if now - self._swept > self.window * 4:  # раз в несколько окон чистим забытые ключи
            self._swept = now
            for k in [k for k, q in self._hits.items() if not q or now - q[-1] > self.window]:
                del self._hits[k]
        q = self._hits.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


def client_ip(request):
    """За прокси Render настоящий адрес добавляется в конец X-Forwarded-For: берём последний элемент,
    а не первый (первый клиент может подделать)."""
    fwd = request.headers.get("X-Forwarded-For", "")
    if fwd:
        return fwd.split(",")[-1].strip()[:64]
    return request.remote or "?"


async def add_security_headers(request, response):
    for k, v in HEADERS.items():
        response.headers.setdefault(k, v)
