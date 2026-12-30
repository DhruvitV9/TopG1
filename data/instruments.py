"""Stock universe loading and instrument-key validation."""
from __future__ import annotations

import logging
import re

from config.stocks import FNO_STOCKS

log = logging.getLogger(__name__)

_KEY_PATTERN = re.compile(r"^NSE_EQ\|IN[A-Z0-9]{10}$")


def load_universe(stocks: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """Return (valid symbol->key, invalid symbols). Duplicate keys are rejected."""
    stocks = FNO_STOCKS if stocks is None else stocks
    valid: dict[str, str] = {}
    invalid: list[str] = []
    seen_keys: set[str] = set()
    seen_symbols: set[str] = set()
    for symbol, key in stocks.items():
        clean = symbol.strip().upper()
        if not clean or clean in seen_symbols or key in seen_keys or not _KEY_PATTERN.match(key):
            invalid.append(symbol)
            continue
        seen_symbols.add(clean)
        seen_keys.add(key)
        valid[clean] = key
    if invalid:
        log.warning("Ignoring %d invalid or duplicate instrument mappings", len(invalid))
    return valid, invalid
