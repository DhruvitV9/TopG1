"""Single background scanner shared by every dashboard visitor.

One thread does all the work, so scans can never overlap and the number of
viewers does not change the number of Upstox calls.

Candle scans happen once per completed 5-minute candle from 10:00 to 11:40.
If the service starts later in the day, one catch-up scan of today's candles
rebuilds all signals with their original times.
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from config.settings import (CANDLE_MINUTES, CANDLE_SETTLE_SECONDS, ERROR_BACKOFF_SECONDS,
                             IST, MAX_RETRIES_PER_CANDLE, MAX_WORKERS,
                             QUOTE_REFRESH_CLOSED_SECONDS, QUOTE_REFRESH_SECONDS,
                             QUOTE_STALE_SECONDS, RETRY_SECONDS, SIGNAL_WINDOW_END, SIGNAL_WINDOW_START,
                             TOKEN_ENV_VAR, get_token)
from data.instruments import load_universe
from data.market_data import Quote, TradingDay, parse_quotes, trading_day
from data.upstox_client import AuthError, RateLimitError, UpstoxClient, UpstoxError
from strategy.candles import at, completed_candles
from strategy.orb_calculator import calculate_orb
from strategy.signal_engine import Signal, SignalStore, change_percent, evaluate_stock

log = logging.getLogger(__name__)


def now_ist() -> datetime:
    return datetime.now(IST)


def latest_target(now: datetime) -> datetime | None:
    """Latest completed candle close that matters for signals, or None before 10:00."""
    day = now.date()
    settled = now - timedelta(seconds=CANDLE_SETTLE_SECONDS)
    floored = settled.replace(minute=settled.minute - settled.minute % CANDLE_MINUTES,
                              second=0, microsecond=0)
    target = min(floored, at(day, SIGNAL_WINDOW_END))
    return target if target >= at(day, SIGNAL_WINDOW_START) else None


@dataclass(frozen=True)
class Row:
    symbol: str
    direction: str
    change: float | None
    orb_time: datetime
    extension_time: datetime


@dataclass(frozen=True)
class Snapshot:
    now: datetime
    market_open: bool
    last_update: datetime | None
    scanned: int
    total: int
    rows: list[Row] = field(default_factory=list)
    scanning: bool = False
    errors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


class ScannerService:
    def __init__(self, client_factory=None, clock=now_ist, universe=None):
        self.universe, self.invalid = load_universe(universe)
        self._clock = clock
        self._client_factory = client_factory or (lambda: UpstoxClient(get_token()))
        self._client = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.store = SignalStore()
        self._day: date | None = None
        self._reset_day(None)

    # ----- lifecycle -----------------------------------------------------
    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._run, name="orb-scanner", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:  # keep the thread alive
                log.error("Scanner tick failed: %s", type(exc).__name__)
                self._fatal_error = f"Unexpected scanner error ({type(exc).__name__}). Retrying."
                self._blocked_until = self._clock() + timedelta(seconds=RETRY_SECONDS)
            self._stop.wait(2)

    # ----- state ---------------------------------------------------------
    def _reset_day(self, day: date | None) -> None:
        self._day = day
        self._calendar: TradingDay | None = None
        self._holidays_retry_at: datetime | None = None
        self._calendar_warning = ""
        self._target: datetime | None = None
        self._ok: set[str] = set()
        self._retries = 0
        self._retry_at: datetime | None = None
        self._scan_time: datetime | None = None
        self._scanning = False
        self._quotes: dict[str, Quote] = {}
        self._quotes_attempt: datetime | None = None
        self._quote_error = ""
        self._error = ""          # candle-scan problems
        self._fatal_error = ""    # token / rate-limit / unexpected problems
        self._blocked_until: datetime | None = None

    def _ensure_calendar(self, now: datetime) -> None:
        if self._calendar is not None and self._holidays_retry_at is None:
            return
        if self._holidays_retry_at and now < self._holidays_retry_at:
            return
        try:
            holidays = self._client.market_holidays()
            self._holidays_retry_at = None
            self._calendar_warning = ""
        except AuthError:
            raise
        except UpstoxError as exc:
            holidays = None
            self._holidays_retry_at = now + timedelta(seconds=ERROR_BACKOFF_SECONDS)
            self._calendar_warning = f"Holiday calendar unavailable: {exc}"
        self._calendar = trading_day(now.date(), holidays)

    def tick(self) -> None:
        """One scheduling decision. Called every few seconds by the thread."""
        now = self._clock()
        if now.date() != self._day:
            self._reset_day(now.date())
        if self._blocked_until and now < self._blocked_until:
            return
        try:
            if self._client is None:
                self._client = self._client_factory()
            self._ensure_calendar(now)
            if not self._calendar.is_trading:
                return
            self._refresh_quotes(now)
            self._scan_if_due(now)
        except AuthError as exc:
            self._fail(now, f"{exc} Check the {TOKEN_ENV_VAR} environment variable.")
        except RateLimitError as exc:
            self._fail(now, f"{exc} Scanning is paused briefly.")

    def _fail(self, now: datetime, message: str) -> None:
        log.error(message)
        self._fatal_error = message
        self._scanning = False
        self._blocked_until = now + timedelta(seconds=ERROR_BACKOFF_SECONDS)

    # ----- quotes --------------------------------------------------------
    def _market_open(self, now: datetime) -> bool:
        cal = self._calendar
        return bool(cal and cal.is_trading
                    and at(now.date(), cal.open_time) <= now < at(now.date(), cal.close_time))

    def _refresh_quotes(self, now: datetime) -> None:
        interval = QUOTE_REFRESH_SECONDS if self._market_open(now) else QUOTE_REFRESH_CLOSED_SECONDS
        if self._quotes_attempt and (now - self._quotes_attempt).total_seconds() < interval:
            return
        self._quotes_attempt = now
        keys = list(self.universe.values())
        try:
            received: dict = {}
            for i in range(0, len(keys), 500):
                received.update(self._client.ltp_quotes(keys[i:i + 500]))
        except (AuthError, RateLimitError):
            raise
        except UpstoxError as exc:
            self._quote_error = f"Price refresh failed: {exc}"
            return
        quotes = parse_quotes(received, self.universe, self._clock())
        with self._lock:
            self._quotes.update(quotes)
            self._quote_error = ""
            self._fatal_error = ""

    # ----- candle scan ---------------------------------------------------
    def _scan_if_due(self, now: datetime) -> None:
        target = latest_target(now)
        if target is None:
            return
        symbols = list(self.universe)
        if target != self._target:
            self._retries = 0
        else:
            symbols = [s for s in symbols if s not in self._ok]
            if not symbols or self._retry_at is None or now < self._retry_at:
                return
            self._retries += 1
        self.scan(symbols, target, now)

    def _scan_one(self, symbol: str, day: date, now: datetime, target: datetime):
        raw = self._client.intraday_candles(self.universe[symbol])
        candles = completed_candles(raw, day, now)
        complete = (calculate_orb(candles, day) is not None
                    and candles["close_time"].iloc[-1] >= target)
        return complete, evaluate_stock(symbol, candles, day)

    def scan(self, symbols: list[str], target: datetime, now: datetime) -> None:
        day = now.date()
        first_pass = target != self._target
        ok: set[str] = set()
        signals: list[Signal] = []
        failures = 0
        last_failure = ""
        self._scanning = True
        pool = ThreadPoolExecutor(max_workers=MAX_WORKERS)
        try:
            futures = {pool.submit(self._scan_one, s, day, now, target): s for s in symbols}
            for future in as_completed(futures):
                try:
                    complete, found = future.result()
                except (AuthError, RateLimitError):
                    raise
                except UpstoxError as exc:
                    failures += 1
                    last_failure = str(exc)
                    continue
                signals.extend(found)
                if complete:
                    ok.add(futures[future])
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            self._scanning = False

        finished = self._clock()
        with self._lock:
            self.store.add(signals)
            self._ok = ok if first_pass else self._ok | ok
            self._target = target
            if ok:
                self._scan_time = finished
            if symbols and failures == len(symbols):
                self._error = f"Scan failed for all requested stocks. {last_failure}"
            else:
                self._error = ""
                self._fatal_error = ""
            missing = len(self._ok) < len(self.universe)
            if missing and self._retries < MAX_RETRIES_PER_CANDLE:
                self._retry_at = finished + timedelta(seconds=RETRY_SECONDS)
            elif missing and failures:
                # Request failures (not just absent candles) are retried until they clear.
                self._retry_at = finished + timedelta(seconds=ERROR_BACKOFF_SECONDS)
            else:
                self._retry_at = None
        log.info("Scan to %s: %d/%d complete, %d failed, %d signals today",
                 target.strftime("%H:%M"), len(self._ok), len(self.universe), failures,
                 len(self.store.for_date(day)))

    # ----- view ----------------------------------------------------------
    def snapshot(self) -> Snapshot:
        now = self._clock()
        with self._lock:
            same_day = now.date() == self._day
            market_open = same_day and self._market_open(now)
            rows, errors, notes = [], [], []
            if same_day:
                for signal in self.store.for_date(now.date()):
                    quote = self._quotes.get(signal.symbol)
                    if quote and market_open and \
                            (now - quote.fetched_at).total_seconds() > QUOTE_STALE_SECONDS:
                        quote = None  # never show a stale price as current
                    change = change_percent(quote.last_price, quote.previous_close) if quote else None
                    rows.append(Row(signal.symbol, signal.direction, change,
                                    signal.orb_time, signal.extension_time))
                errors = [e for e in (self._fatal_error, self._error, self._quote_error, self._calendar_warning) if e]
                if self._calendar and not self._calendar.is_trading:
                    notes.append(f"No NSE session today ({self._calendar.description}).")
                elif self._calendar and now < at(now.date(), SIGNAL_WINDOW_START):
                    notes.append("Signals can appear after 10:00 AM IST.")
                missing = len(self.universe) - len(self._ok)
                if self._target and missing:
                    notes.append(f"{missing} stocks have incomplete or unavailable candle data.")
            if self.invalid:
                notes.append(f"{len(self.invalid)} invalid instrument mappings were skipped.")
            return Snapshot(
                now=now, market_open=market_open,
                last_update=self._scan_time if same_day else None,
                scanned=len(self._ok) if same_day else 0, total=len(self.universe),
                rows=rows, scanning=self._scanning,
                errors=tuple(errors), notes=tuple(notes),
            )
