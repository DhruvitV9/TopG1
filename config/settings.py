"""Central configuration. No secrets are stored here."""
from __future__ import annotations

import os
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

TOKEN_ENV_VAR = "UPSTOX_ACCESS_TOKEN"

# NSE regular session
MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

CANDLE_MINUTES = 5

# 45-minute Opening Range: candles covering 09:15 -> 10:00
ORB_MINUTES = 45
# 10-minute range: first 10 minutes of the session, 09:15 -> 09:25.
# Change these two values to use a different window (multiples of 5 minutes).
TEN_MIN_RANGE_START = time(9, 15)
TEN_MIN_RANGE_END = time(9, 25)

# Both breakout candle CLOSE times must fall in this window (inclusive)
SIGNAL_WINDOW_START = time(10, 0)
SIGNAL_WINDOW_END = time(11, 40)

# Seconds to wait after a candle closes before treating it as final
CANDLE_SETTLE_SECONDS = 15

# Upstox documents 50/s, 500/min, 2000/30min per API. We stay below that.
RATE_LIMITS = ((8, 1.0), (450, 60.0), (1800, 1800.0))
MAX_WORKERS = 6

QUOTE_REFRESH_SECONDS = 60
QUOTE_REFRESH_CLOSED_SECONDS = 900
QUOTE_STALE_SECONDS = 300
RETRY_SECONDS = 60
MAX_RETRIES_PER_CANDLE = 2
ERROR_BACKOFF_SECONDS = 300

UI_REFRESH_SECONDS = 5


def load_local_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from a local .env file (never overrides real env vars)."""
    path = path or Path(__file__).resolve().parent.parent / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def get_token() -> str:
    return os.environ.get(TOKEN_ENV_VAR, "").strip()
