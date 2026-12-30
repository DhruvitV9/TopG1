"""45-minute Opening Range (09:15 - 10:00 IST)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from config.settings import (MARKET_OPEN, ORB_MINUTES, SIGNAL_WINDOW_END,
                             SIGNAL_WINDOW_START)
from strategy.candles import at, window_candles


@dataclass(frozen=True)
class OpeningRange:
    high: float
    low: float


def calculate_orb(candles: pd.DataFrame, session_date: date) -> OpeningRange | None:
    """None unless all nine opening-range candles are present."""
    start = at(session_date, MARKET_OPEN)
    selected = window_candles(candles, start, start + timedelta(minutes=ORB_MINUTES))
    if selected is None:
        return None
    return OpeningRange(float(selected["high"].max()), float(selected["low"].min()))


def in_signal_window(close_time: datetime, session_date: date) -> bool:
    """True if a candle close time is within 10:00 - 11:40 IST, inclusive."""
    return (at(session_date, SIGNAL_WINDOW_START) <= close_time
            <= at(session_date, SIGNAL_WINDOW_END))
