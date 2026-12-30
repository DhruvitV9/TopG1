"""Turns Upstox responses into quotes and trading-calendar information."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time

from config.settings import IST, MARKET_CLOSE, MARKET_OPEN


@dataclass(frozen=True)
class Quote:
    last_price: float
    previous_close: float
    fetched_at: datetime


@dataclass(frozen=True)
class TradingDay:
    is_trading: bool
    open_time: time = MARKET_OPEN
    close_time: time = MARKET_CLOSE
    description: str = ""


def _positive(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def parse_quotes(payload: dict, universe: dict[str, str],
                 fetched_at: datetime) -> dict[str, Quote]:
    """symbol->Quote, matched on the exact instrument key Upstox returns."""
    by_key = {key: symbol for symbol, key in universe.items()}
    quotes: dict[str, Quote] = {}
    for item in (payload or {}).values():
        symbol = by_key.get(item.get("instrument_token"))
        if symbol is None:
            continue
        last = _positive(item.get("last_price"))
        previous = _positive(item.get("cp"))
        if last is not None and previous is not None:
            quotes[symbol] = Quote(last, previous, fetched_at)
    return quotes


def _time_from_ms(value) -> time:
    return datetime.fromtimestamp(value / 1000, tz=IST).time()


def trading_day(day: date, holidays: list | None) -> TradingDay:
    """Resolve whether NSE trades on `day`, using the Upstox holiday list.

    If the holiday list is unavailable, weekdays are assumed to be trading days.
    That cannot create signals: on a holiday there are no candles for the date.
    """
    for entry in holidays or []:
        if entry.get("date") != day.isoformat():
            continue
        for exchange in entry.get("open_exchanges") or []:
            if exchange.get("exchange") == "NSE":
                return TradingDay(True, _time_from_ms(exchange["start_time"]),
                                  _time_from_ms(exchange["end_time"]),
                                  entry.get("description", ""))
        if "NSE" in (entry.get("closed_exchanges") or []):
            return TradingDay(False, description=entry.get("description", "Holiday"))
    if day.weekday() >= 5:
        return TradingDay(False, description="Weekend")
    return TradingDay(True)
