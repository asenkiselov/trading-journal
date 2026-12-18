"""What state a plan is in at an instant, and when it is ready and when it expires.

Expiry (PLAN-P0-010): the end of the 10th US trading day after the day it was identified.
"""

from datetime import datetime, time, timedelta

from app.calendar import trading_days_after
from app.journal.grouping import EASTERN, trade_date

EXPIRY_DAYS = 10
WAIT = timedelta(hours=24)  # D-023: entering sooner after the plan is a break

OPEN, LINKED, EXPIRED, CANCELLED = "open", "linked", "expired", "cancelled"
AWAITING = "awaiting_acceptance"
STATES = (OPEN, AWAITING, LINKED, EXPIRED, CANCELLED)


def expires_at(plan):
    last = trading_days_after(trade_date(plan.identified_at), EXPIRY_DAYS)
    return datetime.combine(last + timedelta(days=1), time(), EASTERN)


def ready_at(plan):
    return plan.identified_at + WAIT


def state(plan, at):
    if plan.cancelled_at is not None and plan.cancelled_at <= at:
        return CANCELLED
    if plan.trade_id is not None:
        return LINKED
    if at >= expires_at(plan):
        return EXPIRED
    if plan.by_agent and (plan.accepted_at is None or plan.accepted_at > at):
        return AWAITING
    return OPEN


def is_ready(plan, at):
    """On the ready list (PLAN-P1-002, D10da-6): open, and its 24-hour wait is over."""
    return state(plan, at) == OPEN and at >= ready_at(plan)


def frozen(plan):
    """Once linked, never changed again (PLAN-P0-008)."""
    return plan.ever_linked or plan.trade_id is not None


def counts_before(plan, at):
    """Could this plan cover a trade whose first fill is at `at`? (PLAN-P0-007, 012)"""
    if plan.identified_at >= at:
        return False
    # a cancelled plan is withdrawn for good, also for trades that opened before (D8a-4)
    if plan.cancelled_at is not None:
        return False
    if at >= expires_at(plan):
        return False
    return not plan.by_agent or (plan.accepted_at is not None and plan.accepted_at < at)


def version_before(versions, at):
    """The last version saved before `at` (D8a-2); versions are in the order of saving.

    The first version is saved with the plan, so a linked plan always has one before.
    """
    earlier = [v for v in versions if v.created_at < at]
    return earlier[-1] if earlier else versions[0]
