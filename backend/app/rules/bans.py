"""Which ban, if any, an entry falls under (RUL-P0-009, 016)."""

import re
from functools import lru_cache

from app.journal.grouping import trade_date


@lru_cache(maxsize=4096)
def ticker_key(symbol):
    """One spelling for a ticker: brokers write a share class as "X B", "X.B" or "X-B"."""
    return re.sub(r"[^A-Z0-9]+", " ", symbol.upper()).strip()


def banned_by(bans, symbol, at):
    """The ban in force for `symbol` at that instant, saved before it and not ended by then."""
    day, key = trade_date(at), ticker_key(symbol)
    for ban in bans:
        if (
            ticker_key(ban.symbol) == key
            and ban.from_date <= day <= ban.until_date
            and ban.saved_at < at
            and (ban.ended_at is None or at < ban.ended_at)
        ):
            return ban
    return None


def status(ban, today):
    if ban.ended_at or ban.until_date < today:
        return "ended"
    return "current" if ban.from_date <= today else "upcoming"
