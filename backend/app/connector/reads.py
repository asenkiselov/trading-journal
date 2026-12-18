"""Read tools (API-P0-005, 014, 015). Ids are UUIDs, so no value can reach another route."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.connector.client import STORED
from app.connector.server import tool
from app.plans import state as states
from app.plans.watchlist_api import Status

NOTICE = f"Stored content {STORED}."

Symbol = Annotated[str, Field(min_length=1, max_length=40, description="Ticker, e.g. AAA")]
Day = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$", description="YYYY-MM-DD")]
Broker = Annotated[str, Field(min_length=1, max_length=20, description="Broker, e.g. ibkr")]
Account = Annotated[str, Field(min_length=1, max_length=32, description="The broker's account")]


def stored(data):
    """What the journal keeps, marked as data (D8d-5)."""
    return {"notice": NOTICE, "data": data}


def register(server, api):
    async def get(path, **params):
        return stored(await api.call("GET", path, params=params))

    @tool(server, "journal_list_trades", "GET", "/api/trades", "List trades", read_only=True)
    async def list_trades(
        status: Literal["open", "closed", "needs-review", "voided"] | None = None,
        symbol: Symbol | None = None,
        direction: Literal["long", "short"] | None = None,
        from_date: Day | None = None,
        to_date: Day | None = None,
        setup_id: UUID | None = None,
    ) -> dict:
        """Trades, newest first, with their tranches, results and review fields."""
        return await get(
            "/api/trades",
            status=status,
            symbol=symbol,
            direction=direction,
            setupId=setup_id and str(setup_id),
            **{"from": from_date, "to": to_date},
        )

    @tool(
        server, "journal_get_trade", "GET", "/api/trades/{trade_id}", "Get a trade", read_only=True
    )
    async def get_trade(trade_id: UUID) -> dict:
        """One trade with its fills, tranches, stops and review."""
        return await get(f"/api/trades/{trade_id}")

    @tool(
        server,
        "journal_get_trade_plan",
        "GET",
        "/api/trades/{trade_id}/plan",
        "Get the plan linked to a trade",
        read_only=True,
    )
    async def get_trade_plan(trade_id: UUID) -> dict:
        """The accepted plan a trade is linked to, and how the trade compares with it:
        againstActual puts the plan's entry, stop and size beside the first entry (entry
        difference signed in the trade's favour; percent a fraction; the stop only once confirmed,
        with widerBy when it is further away than planned). Adds are listed, not compared."""
        return await get(f"/api/trades/{trade_id}/plan")

    @tool(server, "journal_list_setups", "GET", "/api/setups", "List setups", read_only=True)
    async def list_setups() -> dict:
        """The trader's setup names and ids; use an id as setupId in a plan."""
        return await get("/api/setups")

    @tool(server, "journal_room_today", "GET", "/api/rules/room", "Room left today", read_only=True)
    async def room_today() -> dict:
        """How much room each limit leaves today, per account, and what is missing to know it."""
        return await get("/api/rules/room")

    @tool(server, "journal_get_rules", "GET", "/api/rules", "Get limits and bans", read_only=True)
    async def get_rules() -> dict:
        """The trader's limits, bans and sector list. Agents cannot change them."""
        return await get("/api/rules")

    @tool(
        server,
        "journal_get_rule_progress",
        "GET",
        "/api/rules/progress",
        "Progress against the rules",
        read_only=True,
    )
    async def get_rule_progress() -> dict:
        """Progress against limits that count over a period."""
        return await get("/api/rules/progress")

    @tool(
        server,
        "journal_list_rule_checks",
        "GET",
        "/api/rules/checks",
        "Rule checks for a trade",
        read_only=True,
    )
    async def list_rule_checks(trade_id: UUID) -> dict:
        """The rule checks made for one trade."""
        return await get("/api/rules/checks", tradeId=str(trade_id))

    @tool(server, "journal_list_breaks", "GET", "/api/breaks", "List rule breaks", read_only=True)
    async def list_breaks(
        status: Literal["unexplained", "explained", "cleared", "retrospective"] | None = None,
        trade_id: UUID | None = None,
    ) -> dict:
        """Rule breaks. Only the trader gives reasons for them."""
        return await get("/api/breaks", status=status, tradeId=trade_id and str(trade_id))

    @tool(server, "journal_list_plans", "GET", "/api/plans", "List plans", read_only=True)
    async def list_plans(
        state: Literal[*states.STATES] | None = None,
        symbol: Symbol | None = None,
        ready: bool = False,
    ) -> dict:
        """Plans with their state; open plans wait for the trader to accept them. ready=True
        lists only open plans whose 24-hour wait is over, oldest first (each plan carries
        ready)."""
        return await get("/api/plans", state=state, symbol=symbol, ready=ready and "true")

    @tool(server, "journal_get_plan", "GET", "/api/plans/{plan_id}", "Get a plan", read_only=True)
    async def get_plan(plan_id: UUID) -> dict:
        """One plan with its sizing and history."""
        return await get(f"/api/plans/{plan_id}")

    @tool(
        server,
        "journal_list_watchlist",
        "GET",
        "/api/watchlist",
        "List the watchlist",
        read_only=True,
    )
    async def list_watchlist(status: Status | None = None) -> dict:
        """Watchlist entries."""
        return await get("/api/watchlist", status=status)

    @tool(
        server,
        "journal_get_watch_history",
        "GET",
        "/api/watchlist/{entry_id}/history",
        "Watchlist entry history",
        read_only=True,
    )
    async def get_watch_history(entry_id: UUID) -> dict:
        """Every change to one watchlist entry, and who made it."""
        return await get(f"/api/watchlist/{entry_id}/history")

    @tool(
        server,
        "journal_get_statistics",
        "GET",
        "/api/statistics",
        "Trading statistics",
        read_only=True,
    )
    async def get_statistics(
        from_date: Day | None = None,
        to_date: Day | None = None,
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
    ) -> dict:
        """The trader's statistics, as the Statistics screen shows them: counts, win rate,
        winners and losers, expectancy, average R with how many trades it rests on, and the
        account figures (which no filter changes). Closed trades are picked by exit date.
        Check provisional before drawing conclusions."""
        return await get(
            "/api/statistics",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **{"from": from_date, "to": to_date},
        )

    @tool(
        server,
        "journal_list_bars_needed",
        "GET",
        "/api/bars/needed",
        "Price bars the app still needs",
        read_only=True,
    )
    async def list_bars_needed() -> dict:
        """The daily bars exit quality and the S&P 500 line still need: ranges of US trading
        days by symbol (SPY for the S&P line), at most 200, with more true if there are others.
        Symbols are in the app's form (a share class after a space, "BRK B"); send them back in
        that form or the broker's, both are matched. Fetch them from the broker's daily history
        and send them with journal_upload_bars; never make a bar up."""
        return await get("/api/bars/needed")

    @tool(
        server,
        "journal_get_exit_quality",
        "GET",
        "/api/statistics/exit-quality",
        "Exit quality",
        read_only=True,
    )
    async def get_exit_quality(
        from_date: Day | None = None,
        to_date: Day | None = None,
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
    ) -> dict:
        """For closed trades, picked by exit date: the best and worst price while open and the
        move 10 trading days after the exit, with averages. percent is a fraction (0.12 = 12%)
        of the average entry, or of the average exit for the move after it. Every move is
        signed in the trade's favour: positive means the price went the trade's way, so for a
        short a positive move is a fall. R only where countsForR is true. Daily bars: entry and
        exit days use the whole day's range. no_data: bars are missing. not_yet: a bar it needs
        is for a session that has not closed (the exit day, or the 10th trading day after it).
        splitCheck asks whether a split is behind a large gap. counts overlap: one trade can
        have data while open and be missing its 10th day; trades is the number of trades."""
        return await get(
            "/api/statistics/exit-quality",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **{"from": from_date, "to": to_date},
        )

    def account_of(broker, account):
        return {"broker": broker, "account": account}

    @tool(
        server,
        "journal_get_weekly",
        "GET",
        "/api/statistics/weekly",
        "Weekly results",
        read_only=True,
    )
    async def get_weekly(
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
        broker: Broker | None = None,
        account: Account | None = None,
    ) -> dict:
        """One row per week (Monday to Sunday, newest first, empty weeks included) of the trades
        closed in it: trades, wins, losses, break-even, net and win rate. Give the broker and the
        account together, or neither."""
        return await get(
            "/api/statistics/weekly",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **account_of(broker, account),
        )

    @tool(
        server,
        "journal_get_monthly",
        "GET",
        "/api/statistics/monthly",
        "Monthly results and balances",
        read_only=True,
    )
    async def get_monthly(
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
        broker: Broker | None = None,
        account: Account | None = None,
    ) -> dict:
        """One row per month (newest first) of the trades closed in it, with average R and how
        many trades it rests on, and the account's balance: start, end, trade net, deposits,
        withdrawals and other (open trades, interest, dividends, fees), which add up. Balances
        are for one account: the one named, or the only one; filters never change them."""
        return await get(
            "/api/statistics/monthly",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **account_of(broker, account),
        )

    @tool(
        server,
        "journal_get_equity",
        "GET",
        "/api/statistics/equity",
        "Equity curve and drawdown",
        read_only=True,
    )
    async def get_equity(broker: Broker | None = None, account: Account | None = None) -> dict:
        """Each account's daily value with money put in or taken out, its time-weighted return,
        drawdown from the highest point (deposits are never gains) and the deepest drawdown."""
        return await get("/api/statistics/equity", **account_of(broker, account))

    @tool(
        server,
        "journal_get_breakdowns",
        "GET",
        "/api/statistics/breakdowns",
        "Results by setup, sector, direction, weekday and holding time",
        read_only=True,
    )
    async def get_breakdowns(
        from_date: Day | None = None,
        to_date: Day | None = None,
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
    ) -> dict:
        """Closed trades grouped by setup, sector, direction, weekday of entry and holding time,
        each group with trades, win rate, net, expectancy and average R; groups add up to the
        total. Groups marked small have under 10 trades: do not draw conclusions from them."""
        return await get(
            "/api/statistics/breakdowns",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **{"from": from_date, "to": to_date},
        )

    @tool(
        server,
        "journal_get_mistake_costs",
        "GET",
        "/api/statistics/mistakes",
        "What rule breaks and mistakes cost",
        read_only=True,
    )
    async def get_mistake_costs(
        from_date: Day | None = None,
        to_date: Day | None = None,
        setup_id: UUID | None = None,
        direction: Literal["long", "short"] | None = None,
    ) -> dict:
        """Closed trades with a rule break against clean ones, per rule, per mistake tag, and
        planned against unplanned against not checked. A trade with two breaks or tags is in
        both rows, so per-rule and per-tag rows are not added together."""
        return await get(
            "/api/statistics/mistakes",
            setupId=setup_id and str(setup_id),
            direction=direction,
            **{"from": from_date, "to": to_date},
        )

    @tool(
        server,
        "journal_list_exit_reasons",
        "GET",
        "/api/exit-reasons",
        "List exit reasons",
        read_only=True,
    )
    async def list_exit_reasons() -> dict:
        """The trader's exit reasons; an id goes in an exitReason offer."""
        return await get("/api/exit-reasons")

    @tool(
        server,
        "journal_list_mistake_tags",
        "GET",
        "/api/mistake-tags",
        "List mistake tags",
        read_only=True,
    )
    async def list_mistake_tags() -> dict:
        """The trader's mistake tags; ids go in a mistakeTags offer."""
        return await get("/api/mistake-tags")

    @tool(server, "journal_get_account", "GET", "/api/account", "Account balances", read_only=True)
    async def get_account() -> dict:
        """Cash and equity per account as the journal knows them."""
        return await get("/api/account")

    @tool(
        server,
        "journal_get_sync_status",
        "GET",
        "/api/sync/status",
        "Broker sync status",
        read_only=True,
    )
    async def get_sync_status() -> dict:
        """When the broker was last read and how it went. The broker token is never shown."""
        return await get("/api/sync/status")
