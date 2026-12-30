"""Levels in these tests: ORB 110/90, 100% extensions 124/76."""
from datetime import timedelta

import pytest
import requests

from dashboard.components import TABLE_COLUMNS, table_html
from data.upstox_client import AuthError, NetworkError, RateLimiter, UpstoxClient
from helpers import DAY, at, candles, raw_candles
from scheduling.scheduler import ScannerService, latest_target
from strategy.signal_engine import BEARISH, BULLISH, SignalStore, evaluate_stock


def run(**kwargs):
    return evaluate_stock("TEST", candles(**kwargs), DAY)


def test_bullish_orb_close_then_extension_close():
    [signal] = run(closes={"10:05": 111.0, "10:20": 125.0})
    assert signal.direction == BULLISH
    assert (signal.orb_time, signal.extension_time) == (at("10:05"), at("10:20"))


def test_bearish_orb_close_then_extension_close():
    [signal] = run(closes={"10:10": 89.0, "10:30": 75.0})
    assert signal.direction == BEARISH
    assert (signal.orb_time, signal.extension_time) == (at("10:10"), at("10:30"))


def test_wick_above_orb_high_is_not_a_breakout():
    assert run(wicks={"10:05": (130.0, 99.0)}) == []
    # A later extension close is then only the ORB event, not a full signal.
    assert run(wicks={"10:05": (130.0, 99.0)}, closes={"10:20": 125.0}) == []


def test_wick_below_orb_low_is_not_a_breakout():
    assert run(wicks={"10:05": (101.0, 70.0)}) == []
    assert run(wicks={"10:05": (101.0, 70.0)}, closes={"10:20": 75.0}) == []


def test_wick_beyond_extension_is_not_enough():
    assert run(closes={"10:05": 111.0}, wicks={"10:20": (130.0, 99.0)}) == []


def test_close_equal_to_a_level_is_not_a_breakout():
    assert run(closes={"10:05": 110.0, "10:20": 125.0}) == []
    assert run(closes={"10:05": 111.0, "10:20": 124.0}) == []


def test_extension_before_orb_breakout_cannot_be_reused():
    # The extension level is crossed only before any ORB close can happen:
    # the candle that breaks the ORB is also beyond the extension.
    assert run(closes={"10:05": 125.0}) == []


def test_extension_close_after_orb_breakout_is_valid():
    [signal] = run(closes={"10:05": 125.0, "10:10": 126.0})
    assert (signal.orb_time, signal.extension_time) == (at("10:05"), at("10:10"))


def test_extension_below_orb_high_still_needs_a_later_close():
    # 10M 101/99 -> extension 103, inside the ORB range.
    raw = raw_candles(closes={"10:05": 104.0, "10:10": 111.0, "10:15": 104.0})
    for row in raw:
        if row[0] < at("09:25").isoformat():
            row[2], row[3] = 101.0, 99.0
    from strategy.candles import completed_candles
    [signal] = evaluate_stock("TEST", completed_candles(raw, DAY, at("16:00")), DAY)
    assert (signal.orb_time, signal.extension_time) == (at("10:10"), at("10:15"))


def test_orb_breakout_after_1140_gives_no_signal():
    assert run(closes={"11:45": 111.0, "11:50": 125.0}) == []


def test_extension_breakout_after_1140_gives_no_signal():
    assert run(closes={"11:00": 111.0, "11:45": 125.0}) == []


def test_exactly_1140_qualifies():
    [signal] = run(closes={"11:35": 111.0, "11:40": 125.0})
    assert signal.extension_time == at("11:40")


def test_candle_closing_at_1000_belongs_to_the_opening_range():
    assert run(closes={"10:00": 111.0, "10:05": 111.0, "10:10": 125.0}) == []


@pytest.mark.parametrize("skip", ["09:20", "09:45", "10:10"])
def test_missing_candle_never_creates_a_signal(skip):
    assert run(closes={"10:05": 111.0, "10:20": 125.0}, skip=(skip,)) == []


def test_repeated_scans_do_not_duplicate_and_keep_original_times():
    store = SignalStore()
    closes = {"10:05": 111.0, "10:20": 125.0}
    store.add(run(closes=closes, until="10:25"))
    store.add(run(closes=closes | {"10:35": 126.0}))
    store.add(run(closes={"10:15": 111.0, "10:30": 125.0}))  # revised data
    [signal] = store.for_date(DAY)
    assert (signal.orb_time, signal.extension_time) == (at("10:05"), at("10:20"))


def test_latest_target():
    assert latest_target(at("09:59")) is None
    assert latest_target(at("10:00")) is None  # not yet settled
    assert latest_target(at("10:00") + timedelta(seconds=20)) == at("10:00")
    assert latest_target(at("10:07")) == at("10:05")
    assert latest_target(at("14:00")) == at("11:40")


class FakeClient:
    def __init__(self, clock):
        self.clock = clock
        self.candle_calls = 0

    def market_holidays(self):
        return []

    def ltp_quotes(self, keys):
        return {"NSE_EQ:AAA": {"instrument_token": "NSE_EQ|INE000000001",
                               "last_price": 126.0, "cp": 120.0}}

    def intraday_candles(self, key):
        self.candle_calls += 1
        return raw_candles(closes={"10:05": 111.0, "10:20": 125.0}, until="11:40")


def test_scheduler_scans_once_per_candle_and_recovers_late_start():
    now = [at("14:00")]
    client = FakeClient(now)
    service = ScannerService(client_factory=lambda: client, clock=lambda: now[0],
                             universe={"AAA": "NSE_EQ|INE000000001"})
    for _ in range(3):
        service.tick()
        now[0] += timedelta(minutes=5)
    snapshot = service.snapshot()
    assert client.candle_calls == 1
    assert (snapshot.scanned, snapshot.total, len(snapshot.rows)) == (1, 1, 1)
    assert snapshot.rows[0].orb_time == at("10:05")
    assert round(snapshot.rows[0].change, 2) == 5.0


def test_scheduler_reports_auth_failure_without_signals():
    class Rejected(FakeClient):
        def market_holidays(self):
            raise AuthError("Upstox rejected the token (401).")

    service = ScannerService(client_factory=lambda: Rejected(None), clock=lambda: at("10:30"),
                             universe={"AAA": "NSE_EQ|INE000000001"})
    service.tick()
    snapshot = service.snapshot()
    assert snapshot.rows == [] and snapshot.scanned == 0
    assert "401" in snapshot.errors[0]


class FailingSession:
    def __init__(self, status=None):
        self.status = status

    def get(self, *args, **kwargs):
        if self.status is None:
            raise requests.ConnectionError("Bearer SECRET-TOKEN")
        response = requests.Response()
        response.status_code = self.status
        response._content = b"{}"
        return response


@pytest.mark.parametrize("status,error", [(401, AuthError), (403, AuthError), (None, NetworkError)])
def test_client_errors_never_contain_the_token(status, error):
    client = UpstoxClient("SECRET-TOKEN", session=FailingSession(status), sleep=lambda _: None)
    with pytest.raises(error) as caught:
        client.market_holidays()
    assert "SECRET-TOKEN" not in str(caught.value) + repr(client)


def test_rate_limiter_waits_when_window_is_full():
    now = [0.0]
    limiter = RateLimiter(((2, 1.0), (3, 10.0)), clock=lambda: now[0],
                          sleep=lambda s: now.__setitem__(0, now[0] + s))
    stamps = []
    for _ in range(4):
        limiter.acquire()
        stamps.append(now[0])
    assert stamps == [0.0, 0.0, 1.0, 10.0]


def test_table_has_exactly_the_five_columns():
    html = table_html([])
    assert TABLE_COLUMNS == ("Stock", "Direction", "Change %", "45 ORB", "10M")
    assert html.count("<th>") == 5
