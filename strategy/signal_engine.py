"""Ordered two-event signal process, signal store and daily Change %.

State per stock and direction:
  WAIT_ORB        a candle CLOSES beyond the 45-minute opening range
  WAIT_EXTENSION  a strictly LATER candle CLOSES beyond the 100% extension
Both closes must be within 10:00-11:40 IST inclusive. Only the first
qualifying signal per stock and direction per day is produced.

Note: the candle closing at exactly 10:00 is part of the opening range, so it
can never close outside it. The earliest possible ORB close is therefore 10:05.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd

from strategy.extension_calculator import calculate_extension
from strategy.orb_calculator import calculate_orb, in_signal_window

BULLISH = "BULLISH"
BEARISH = "BEARISH"


@dataclass(frozen=True)
class Signal:
    symbol: str
    direction: str
    orb_time: datetime
    extension_time: datetime

    @property
    def key(self) -> tuple[date, str, str]:
        return self.orb_time.date(), self.symbol, self.direction


def evaluate_stock(symbol: str, candles: pd.DataFrame, session_date: date) -> list[Signal]:
    """`candles` must come from strategy.candles.completed_candles."""
    orb = calculate_orb(candles, session_date)
    extension = calculate_extension(candles, session_date)
    if orb is None or extension is None:
        return []

    orb_times: dict[str, datetime | None] = {BULLISH: None, BEARISH: None}
    done: dict[str, Signal] = {}
    for close_time, close in zip(candles["close_time"], candles["close"]):
        close_time = close_time.to_pydatetime()
        if not in_signal_window(close_time, session_date):
            continue
        for direction, breaks_orb, breaks_extension in (
            (BULLISH, close > orb.high, close > extension.bullish),
            (BEARISH, close < orb.low, close < extension.bearish),
        ):
            if direction in done:
                continue
            if orb_times[direction] is None:
                if breaks_orb:
                    # This candle cannot also count as the extension event.
                    orb_times[direction] = close_time
            elif breaks_extension:
                done[direction] = Signal(symbol, direction, orb_times[direction], close_time)
    return sorted(done.values(), key=lambda s: s.extension_time)


class SignalStore:
    """Keeps the first signal per (date, stock, direction); repeats are ignored."""

    def __init__(self) -> None:
        self._signals: dict[tuple, Signal] = {}

    def add(self, signals) -> None:
        for signal in signals:
            self._signals.setdefault(signal.key, signal)

    def for_date(self, day: date) -> list[Signal]:
        """Newest extension close first."""
        found = [s for s in self._signals.values() if s.orb_time.date() == day]
        found.sort(key=lambda s: s.symbol)
        found.sort(key=lambda s: s.extension_time, reverse=True)
        return found


def change_percent(current: float | None, previous_close: float | None) -> float | None:
    if current is None or previous_close is None or not previous_close > 0:
        return None
    return (current - previous_close) / previous_close * 100


def format_change(value: float | None) -> str:
    if value is None:
        return "—"
    rounded = round(value, 2)
    return "0.00%" if rounded == 0 else f"{rounded:+.2f}%"
