"""What mistakes cost: trades with a break against clean ones, per rule, per mistake tag, and
planned against unplanned (PERF-P0-012; D-023, D9c-4, D9c-5).

A trade with two breaks or two tags is in both rows, so those rows are not added together. Broken
and clean, and planned, unplanned and not checked, each cover every closed trade once. Pure.
"""

from dataclasses import dataclass

from app.performance.breakdowns import row

# entering against the plan is a break (D-023)
PLAN_RULES = frozenset({"noPlan", "planFail", "planTooSoon"})


@dataclass(frozen=True)
class Marks:
    rules: frozenset[str]  # rules with a break on the trade that is not cleared
    tags: frozenset[tuple[str, str]]  # (id, name) of its mistake tags
    linked: bool  # a plan is linked to the trade


def _plan_group(marks):
    if marks.rules & PLAN_RULES:
        return "unplanned"
    return "planned" if marks.linked else "unchecked"


def _overlapping(closed, keys_of):
    groups = {}
    for marks, result in closed:
        for key in keys_of(marks):
            groups.setdefault(key, []).append(result)
    return groups


def mistakes(trades):
    closed = [(m, r) for m, r in trades if r.result != "open"]
    broken = [r for m, r in closed if m.rules]
    clean = [r for m, r in closed if not m.rules]

    rules = _overlapping(closed, lambda m: m.rules)
    by_rule = sorted(
        (row(rule, rule, results) for rule, results in rules.items()),
        key=lambda r: (-r["trades"], r["key"]),
    )

    tags = _overlapping(closed, lambda m: m.tags)
    by_tag = sorted(
        (row(tag[0], tag[1], results) for tag, results in tags.items()),
        key=lambda r: (-r["trades"], r["label"].lower()),
    )
    untagged = [r for m, r in closed if not m.tags]
    if untagged:
        by_tag.append(row(None, "No mistake tag", untagged))

    plans = {"planned": [], "unplanned": [], "unchecked": []}
    for marks, result in closed:
        plans[_plan_group(marks)].append(result)
    labels = {"planned": "Planned", "unplanned": "Unplanned", "unchecked": "Not checked"}
    return {
        "overall": [row("clean", "Clean", clean), row("broken", "With a break", broken)],
        "byRule": by_rule,
        "byTag": by_tag,
        "plans": [row(key, labels[key], results) for key, results in plans.items()],
    }
