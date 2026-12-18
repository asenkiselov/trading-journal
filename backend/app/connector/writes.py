"""Write tools: exactly the writes in AGENT_ROUTES other than research (API-P0-009, 010, 012, 015).

The inputs are the app's own request models, so the connector cannot drift from what the app takes.
Nothing here can accept, confirm, share, void or delete: those tools do not exist (API-P0-011).
"""

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field

from app.agents.entries import TRADE_FIELDS
from app.agents.entries_api import SectorOffer
from app.bars.api import BarsIn
from app.connector.server import tool
from app.plans.api import PlanIn
from app.plans.watchlist_api import EntryChange, NewEntry


def sent(model):
    return model.model_dump(mode="json", by_alias=True, exclude_unset=True)


def register(server, api):
    @tool(server, "journal_size_plan", "POST", "/api/plans/size", "Size a plan", read_only=True)
    async def size_plan(plan: PlanIn) -> dict:
        """Works out shares and risk for a plan from the trader's limits, without saving it."""
        return await api.call("POST", "/api/plans/size", sent(plan))

    @tool(server, "journal_add_plan", "POST", "/api/plans", "Draft a plan", read_only=False)
    async def add_plan(plan: PlanIn) -> dict:
        """Saves a plan draft. It stays open until the trader accepts it in the app; you cannot
        accept it. setupId comes from journal_list_setups; an unknown setup goes in setupText."""
        return await api.call("POST", "/api/plans", sent(plan))

    @tool(
        server,
        "journal_change_plan",
        "PUT",
        "/api/plans/{plan_id}",
        "Change a plan draft",
        read_only=False,
        idempotent=True,
    )
    async def change_plan(plan_id: UUID, plan: PlanIn) -> dict:
        """Replaces a plan draft you made, while it is still open. The trader still accepts it."""
        return await api.call("PUT", f"/api/plans/{plan_id}", sent(plan))

    @tool(
        server,
        "journal_add_watch",
        "POST",
        "/api/watchlist",
        "Add to the watchlist",
        read_only=False,
    )
    async def add_watch(entry: NewEntry) -> dict:
        """Adds a watchlist entry: WATCH, NOT YET or NO, with an optional pivot and alert price."""
        return await api.call("POST", "/api/watchlist", sent(entry))

    @tool(
        server,
        "journal_change_watch",
        "PATCH",
        "/api/watchlist/{entry_id}",
        "Change a watchlist entry",
        read_only=False,
        idempotent=True,
    )
    async def change_watch(entry_id: UUID, change: EntryChange) -> dict:
        """Changes the fields you send on a watchlist entry; each change is kept in its history."""
        return await api.call("PATCH", f"/api/watchlist/{entry_id}", sent(change))

    @tool(
        server,
        "journal_upload_bars",
        "POST",
        "/api/bars",
        "Upload daily price bars",
        read_only=False,
        idempotent=True,
    )
    async def upload_bars(bars: BarsIn) -> dict:
        """Uploads up to 2,000 daily bars (open, high, low, close, optional volume) as the broker
        gives them, for the days journal_list_bars_needed names. A day sent again replaces its
        values; the same values again change nothing. One bad bar refuses the whole upload: each
        day must be a US trading day whose session has closed, prices above zero, and low at
        most open and close, which are at most high. Prices are kept to 6 decimal places."""
        return await api.call("POST", "/api/bars", sent(bars))

    @tool(
        server,
        "journal_request_sync",
        "POST",
        "/api/sync",
        "Request a broker sync",
        read_only=False,
    )
    async def request_sync() -> dict:
        """Asks the app to read the broker now with its saved token, which is never shown. Read
        the outcome with journal_get_sync_status."""
        return await api.call("POST", "/api/sync")

    @tool(
        server,
        "journal_offer_value",
        "POST",
        "/api/trades/{trade_id}/agent-entries",
        "Offer a value for a blank trade field",
        read_only=False,
    )
    async def offer_value(
        trade_id: UUID,
        field: Literal[*TRADE_FIELDS],
        value: Annotated[dict[str, Any], Field(description='e.g. {"text": "made-up lesson"}')],
    ) -> dict:
        """Offers a value for a trade field that is still blank. It waits for the trader to
        confirm it; a filled field, or one with a value already waiting, is refused with that
        value. Values: setup {"setupId"} or {"text"}; stop {"price": "12.5"}; exitReason
        {"exitReasonId"} from journal_list_exit_reasons; mistakeTags {"ids": [...]} from
        journal_list_mistake_tags; lesson and notes {"text"}."""
        return await api.call(
            "POST", f"/api/trades/{trade_id}/agent-entries", {"field": field, "value": value}
        )

    @tool(
        server,
        "journal_offer_sector",
        "POST",
        "/api/rules/sectors/agent-entries",
        "Offer a sector for a ticker",
        read_only=False,
    )
    async def offer_sector(offer: SectorOffer) -> dict:
        """Offers the sector of a ticker that has none. It waits for the trader to confirm it."""
        return await api.call("POST", "/api/rules/sectors/agent-entries", sent(offer))
