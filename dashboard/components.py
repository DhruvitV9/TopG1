"""Pure HTML builders for the dashboard (easy to test, all values escaped)."""
from __future__ import annotations

from datetime import datetime
from html import escape

from scheduling.scheduler import Row, Snapshot
from strategy.signal_engine import BEARISH, BULLISH, change_percent, format_change  # noqa: F401

TABLE_COLUMNS = ("Stock", "Direction", "Change %", "45 ORB", "10M")


def clock_text(value: datetime | None, seconds: bool = False) -> str:
    if value is None:
        return "—"
    return value.strftime("%I:%M:%S %p" if seconds else "%I:%M %p")


def _change_class(value: float | None) -> str:
    if value is None or round(value, 2) == 0:
        return "orb-muted"
    return "orb-up" if value > 0 else "orb-down"


def table_html(rows: list[Row], empty_message: str = "No qualifying signals") -> str:
    head = "".join(f"<th>{name}</th>" for name in TABLE_COLUMNS)
    body = []
    for row in rows:
        side = "orb-up" if row.direction == BULLISH else "orb-down"
        body.append(
            f'<tr><td class="sym">{escape(row.symbol)}</td>'
            f'<td class="{side}">{escape(row.direction)}</td>'
            f'<td class="{_change_class(row.change)}">{format_change(row.change)}</td>'
            f"<td>{clock_text(row.orb_time)}</td>"
            f"<td>{clock_text(row.extension_time)}</td></tr>"
        )
    if not body:
        body.append(f'<tr><td class="empty" colspan="5">{escape(empty_message)}</td></tr>')
    return (f'<div class="orb-wrap"><table class="orb"><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def header_html(snapshot: Snapshot) -> str:
    bullish = sum(r.direction == BULLISH for r in snapshot.rows)
    bearish = sum(r.direction == BEARISH for r in snapshot.rows)
    status = ("OPEN", "orb-up") if snapshot.market_open else ("CLOSED", "orb-down")
    cards = (
        ("IST time", clock_text(snapshot.now, seconds=True), ""),
        ("Market", status[0], status[1]),
        ("Last update", clock_text(snapshot.last_update, seconds=True), ""),
        ("Stocks scanned", f"{snapshot.scanned} / {snapshot.total}", ""),
        ("Bullish", str(bullish), "orb-up"),
        ("Bearish", str(bearish), "orb-down"),
    )
    return '<div class="orb-cards">' + "".join(
        f'<div class="orb-card"><div class="orb-label">{label}</div>'
        f'<div class="orb-value {css}">{value}</div></div>'
        for label, value, css in cards
    ) + "</div>"


def messages_html(errors, notes) -> str:
    return ("".join(f'<div class="orb-msg orb-error">{escape(e)}</div>' for e in errors)
            + "".join(f'<div class="orb-msg orb-note">{escape(n)}</div>' for n in notes))
