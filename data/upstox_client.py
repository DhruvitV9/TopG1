"""Thin, read-only Upstox REST client with throttling and safe error handling.

Only GET endpoints covered by the Upstox Analytics Token are used.
The token is never logged and never included in exception messages.
"""
from __future__ import annotations

import logging
import threading
import time as time_module
from collections import deque
from urllib.parse import quote

import requests

from config.settings import RATE_LIMITS

log = logging.getLogger(__name__)

BASE_URL = "https://api.upstox.com"


class UpstoxError(Exception):
    """Any Upstox failure. Messages are safe to show to the public."""


class AuthError(UpstoxError):
    """Token missing, invalid, expired or lacking permission."""


class RateLimitError(UpstoxError):
    pass


class NetworkError(UpstoxError):
    pass


class RateLimiter:
    """Thread-safe sliding-window limiter enforcing several windows at once."""

    def __init__(self, limits=RATE_LIMITS, clock=time_module.monotonic, sleep=time_module.sleep):
        self.limits = tuple(limits)
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._calls: deque[float] = deque()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = self._clock()
                longest = max(window for _, window in self.limits)
                while self._calls and now - self._calls[0] >= longest:
                    self._calls.popleft()
                wait = 0.0
                for count, window in self.limits:
                    if len(self._calls) >= count:
                        wait = max(wait, self._calls[-count] + window - now)
                if wait <= 0:
                    self._calls.append(now)
                    return
            self._sleep(min(wait, 5.0))


class UpstoxClient:
    def __init__(self, token: str, limiter: RateLimiter | None = None,
                 session: requests.Session | None = None, sleep=time_module.sleep):
        if not token:
            raise AuthError("UPSTOX_ACCESS_TOKEN is not set.")
        self._token = token
        self._limiter = limiter or RateLimiter()
        self._session = session or requests.Session()
        self._sleep = sleep

    def __repr__(self) -> str:
        return "UpstoxClient(token=***)"

    def _get(self, path: str, params: dict | None = None, attempts: int = 3):
        headers = {"Accept": "application/json", "Authorization": f"Bearer {self._token}"}
        error: UpstoxError = UpstoxError("Upstox request failed.")
        for attempt in range(attempts):
            self._limiter.acquire()
            delay = 2 ** attempt
            try:
                response = self._session.get(BASE_URL + path, params=params,
                                             headers=headers, timeout=15)
            except requests.RequestException as exc:
                error = NetworkError(f"Network error reaching Upstox ({type(exc).__name__}).")
            else:
                status = response.status_code
                if status == 401:
                    raise AuthError("Upstox rejected the token (401): invalid, expired or revoked.")
                if status == 403:
                    raise AuthError("Upstox denied access (403): the token lacks permission "
                                    "for this endpoint.")
                if status == 429:
                    error = RateLimitError("Upstox rate limit reached (429).")
                    retry_after = response.headers.get("Retry-After", "")
                    if retry_after.isdigit():
                        delay = min(int(retry_after), 30)
                elif status >= 500:
                    error = UpstoxError(f"Upstox server error ({status}).")
                else:
                    try:
                        body = response.json()
                    except ValueError:
                        body = {}
                    if status == 200 and body.get("status") == "success":
                        return body.get("data")
                    errors = body.get("errors") or [{}]
                    code = errors[0].get("errorCode", "unknown")
                    raise UpstoxError(f"Upstox request failed ({status}, code {code}).")
            if attempt < attempts - 1:
                self._sleep(delay)
        raise error

    def intraday_candles(self, instrument_key: str) -> list:
        """V3 intraday 5-minute candles. Timestamps are candle START times (IST)."""
        data = self._get(
            f"/v3/historical-candle/intraday/{quote(instrument_key, safe='')}/minutes/5"
        )
        return (data or {}).get("candles") or []

    def ltp_quotes(self, instrument_keys: list[str]) -> dict:
        """V3 LTP quotes (max 500 keys). `cp` is the previous trading day's close."""
        return self._get("/v3/market-quote/ltp",
                         params={"instrument_key": ",".join(instrument_keys)}) or {}

    def market_holidays(self) -> list:
        return self._get("/v2/market/holidays") or []
