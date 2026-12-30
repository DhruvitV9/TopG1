"""Synthetic candles for tests only. Production code never imports this module."""
from datetime import date, datetime, timedelta

from config.settings import IST
from strategy.candles import completed_candles

DAY = date(2025, 1, 6)  # a Monday
END_OF_DAY = datetime(2025, 1, 6, 16, 0, tzinfo=IST)

# Opening range: high 110, low 90. First two candles (10M): high 102, low 98.
# Bullish extension = 106 is below the ORB high, so use WIDE=True levels below.
ORB_HIGH, ORB_LOW = 110.0, 90.0
TEN_HIGH, TEN_LOW = 108.0, 92.0
BULL_EXT, BEAR_EXT = 124.0, 76.0


def at(hhmm: str) -> datetime:
    hour, minute = map(int, hhmm.split(":"))
    return datetime(DAY.year, DAY.month, DAY.day, hour, minute, tzinfo=IST)


def raw_candles(closes: dict | None = None, until: str = "12:00",
                wicks: dict | None = None, skip: tuple = ()) -> list:
    """Upstox-shaped rows, newest first.

    `closes` and `wicks` are keyed by candle CLOSE time ("10:05").
    `wicks` values are (high, low). `skip` lists close times to leave out.
    """
    closes, wicks = closes or {}, wicks or {}
    rows = []
    close_time = at("09:20")
    while close_time <= at(until):
        label = close_time.strftime("%H:%M")
        start = close_time - timedelta(minutes=5)
        if label in skip:
            close_time += timedelta(minutes=5)
            continue
        if close_time <= at("09:25"):
            o, h, low, c = 100.0, TEN_HIGH, TEN_LOW, 100.0
        elif label == "09:30":
            o, h, low, c = 100.0, ORB_HIGH, ORB_LOW, 100.0
        else:
            c = closes.get(label, 100.0)
            o, h, low = c, c + 1, c - 1
        if label in wicks:
            h, low = max(wicks[label][0], o, c), min(wicks[label][1], o, c)
        rows.append([start.isoformat(), o, h, low, c, 1000, 0])
        close_time += timedelta(minutes=5)
    return rows[::-1]


def candles(**kwargs):
    return completed_candles(raw_candles(**kwargs), DAY, END_OF_DAY)
