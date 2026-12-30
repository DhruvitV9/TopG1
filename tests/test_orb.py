from datetime import timedelta

from data.instruments import load_universe
from data.market_data import trading_day
from helpers import DAY, ORB_HIGH, ORB_LOW, at, candles, raw_candles
from strategy.candles import completed_candles
from strategy.orb_calculator import calculate_orb, in_signal_window


def test_orb_uses_exactly_the_first_45_minutes():
    frame = candles(closes={"10:05": 150.0})
    orb = calculate_orb(frame, DAY)
    assert (orb.high, orb.low) == (ORB_HIGH, ORB_LOW)


def test_missing_opening_range_candle_gives_no_orb():
    assert calculate_orb(candles(skip=("09:40",)), DAY) is None
    assert calculate_orb(candles(until="09:55"), DAY) is None
    assert calculate_orb(completed_candles([], DAY, at("12:00")), DAY) is None


def test_candle_close_time_is_start_plus_five_minutes():
    frame = candles()
    assert frame["start"].iloc[0] == at("09:15")
    assert frame["close_time"].iloc[0] == at("09:20")


def test_forming_candle_is_excluded():
    raw = raw_candles(until="10:10")
    assert completed_candles(raw, DAY, at("10:07"))["close_time"].iloc[-1] == at("10:05")
    # Inside the settle delay the candle is still not trusted.
    assert completed_candles(raw, DAY, at("10:10"))["close_time"].iloc[-1] == at("10:05")
    settled = at("10:10") + timedelta(seconds=15)
    assert completed_candles(raw, DAY, settled)["close_time"].iloc[-1] == at("10:10")


def test_utc_timestamps_are_converted_to_ist():
    raw = [["2025-01-06T03:45:00+00:00", 100, 101, 99, 100, 1, 0]]
    frame = completed_candles(raw, DAY, at("12:00"))
    assert frame["start"].iloc[0] == at("09:15")
    assert frame["start"].iloc[0].utcoffset() == timedelta(hours=5, minutes=30)


def test_naive_invalid_and_other_day_candles_are_rejected():
    raw = [["2025-01-06T09:15:00", 100, 101, 99, 100, 1, 0]]
    assert completed_candles(raw, DAY, at("12:00")).empty
    raw = [["2025-01-06T09:15:00+05:30", 100, 99, 101, 100, 1, 0]]  # high < low
    assert completed_candles(raw, DAY, at("12:00")).empty
    raw = [["2025-01-03T09:15:00+05:30", 100, 101, 99, 100, 1, 0]]
    assert completed_candles(raw, DAY, at("12:00")).empty


def test_signal_window_boundaries_are_inclusive():
    assert in_signal_window(at("10:00"), DAY)
    assert in_signal_window(at("11:40"), DAY)
    assert not in_signal_window(at("09:55"), DAY)
    assert not in_signal_window(at("11:45"), DAY)
    assert not in_signal_window(at("11:40") + timedelta(seconds=1), DAY)


def test_holidays_weekends_and_special_sessions():
    holiday = [{"date": DAY.isoformat(), "description": "Holiday",
                "closed_exchanges": ["NSE"], "open_exchanges": []}]
    assert not trading_day(DAY, holiday).is_trading
    assert trading_day(DAY, []).is_trading
    saturday = DAY - timedelta(days=2)
    assert not trading_day(saturday, []).is_trading
    special = [{"date": saturday.isoformat(), "open_exchanges": [
        {"exchange": "NSE", "start_time": 1736048700000, "end_time": 1736071200000}]}]
    assert trading_day(saturday, special).is_trading


def test_shipped_universe_is_complete_and_unique():
    valid, invalid = load_universe()
    assert not invalid
    assert len(valid) == 224
    assert len(set(valid.values())) == 224


def test_bad_and_duplicate_mappings_are_rejected():
    valid, invalid = load_universe({"A": "NSE_EQ|INE002A01018", "B": "NSE_EQ|INE002A01018",
                                    "C": "garbage"})
    assert list(valid) == ["A"]
    assert invalid == ["B", "C"]
