"""10-minute range and its 100% extension levels."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd

from config.settings import TEN_MIN_RANGE_END, TEN_MIN_RANGE_START
from strategy.candles import at, window_candles


@dataclass(frozen=True)
class Extension:
    bullish: float  # 10M High + 10M Range
    bearish: float  # 10M Low  - 10M Range


def extension_levels(high: float, low: float) -> Extension | None:
    """None for invalid inputs (non-finite, non-positive, inverted or flat range)."""
    if not all(math.isfinite(v) and v > 0 for v in (high, low)) or high <= low:
        return None
    size = high - low
    # Round away binary floating-point noise so "close == level" is not a breakout.
    return Extension(round(high + size, 4), round(low - size, 4))


def calculate_extension(candles: pd.DataFrame, session_date: date) -> Extension | None:
    selected = window_candles(candles, at(session_date, TEN_MIN_RANGE_START),
                              at(session_date, TEN_MIN_RANGE_END))
    if selected is None:
        return None
    return extension_levels(float(selected["high"].max()), float(selected["low"].min()))
