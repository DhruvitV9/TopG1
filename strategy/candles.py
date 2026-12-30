"""Candle processing.

Timestamp convention (Upstox V3 candles): candle[0] is the START of the candle
in IST, e.g. 09:55 covers 09:55:00-09:59:59 and CLOSES at 10:00.
All strategy time rules are applied to `close_time` = start + 5 minutes.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import pandas as pd

from config.settings import (CANDLE_MINUTES, CANDLE_SETTLE_SECONDS, IST,
                             MARKET_CLOSE, MARKET_OPEN)

COLUMNS = ["start", "close_time", "open", "high", "low", "close"]
STEP = timedelta(minutes=CANDLE_MINUTES)


def at(day: date, clock) -> datetime:
    return datetime.combine(day, clock, tzinfo=IST)


def _parse_row(row) -> tuple | None:
    try:
        start = datetime.fromisoformat(str(row[0]))
        o, h, low, c = (float(row[i]) for i in range(1, 5))
    except (IndexError, TypeError, ValueError):
        return None
    if start.tzinfo is None:
        return None
    if not all(math.isfinite(v) and v > 0 for v in (o, h, low, c)):
        return None
    if h < max(o, c, low) or low > min(o, c):
        return None
    return start.astimezone(IST), o, h, low, c


def completed_candles(raw: list, session_date: date, now: datetime,
                      settle_seconds: int = CANDLE_SETTLE_SECONDS) -> pd.DataFrame:
    """Completed, gap-free 5-minute candles of `session_date`, oldest first.

    The result stops at the first missing or invalid candle after 09:15, so a
    signal can never be derived from data that skips over a hole.
    """
    session_open = at(session_date, MARKET_OPEN)
    session_close = at(session_date, MARKET_CLOSE)
    cutoff = now.astimezone(IST) - timedelta(seconds=settle_seconds)
    by_start: dict[datetime, tuple] = {}
    for row in raw or []:
        parsed = _parse_row(row)
        if parsed is None:
            continue
        start = parsed[0]
        if session_open <= start < session_close and start + STEP <= cutoff:
            by_start.setdefault(start, parsed)

    rows = []
    expected = session_open
    while expected in by_start:
        start, o, h, low, c = by_start[expected]
        rows.append((start, start + STEP, o, h, low, c))
        expected += STEP
    return pd.DataFrame(rows, columns=COLUMNS)


def window_candles(candles: pd.DataFrame, start: datetime, end: datetime) -> pd.DataFrame | None:
    """Candles covering [start, end), or None unless every one is present."""
    if candles.empty:
        return None
    selected = candles[(candles["start"] >= start) & (candles["start"] < end)]
    needed = int((end - start) / STEP)
    if needed <= 0 or len(selected) != needed or selected["start"].nunique() != needed:
        return None
    return selected
