import pytest

from helpers import BEAR_EXT, BULL_EXT, DAY, candles
from strategy.extension_calculator import calculate_extension, extension_levels
from strategy.signal_engine import change_percent, format_change


def test_extension_levels_use_the_first_ten_minutes():
    ext = calculate_extension(candles(closes={"09:35": 105.0}), DAY)
    assert (ext.bullish, ext.bearish) == (BULL_EXT, BEAR_EXT)


def test_missing_ten_minute_candle_gives_no_levels():
    assert calculate_extension(candles(skip=("09:25",)), DAY) is None
    assert calculate_extension(candles(until="09:20"), DAY) is None


@pytest.mark.parametrize("high,low", [(100, 100), (99, 100), (0, -1), (float("nan"), 90)])
def test_invalid_extension_inputs(high, low):
    assert extension_levels(high, low) is None


def test_floating_point_noise_is_removed():
    assert extension_levels(100.3, 100.1).bullish == 100.5


@pytest.mark.parametrize("current,previous,text", [
    (102.5, 100, "+2.50%"),
    (97.0, 100, "-3.00%"),
    (100.0, 100, "0.00%"),
    (99.999999, 100, "0.00%"),
])
def test_change_percent_formatting(current, previous, text):
    assert format_change(change_percent(current, previous)) == text


def test_change_percent_without_data():
    assert change_percent(100, 0) is None
    assert change_percent(None, 100) is None
    assert format_change(None) == "—"
