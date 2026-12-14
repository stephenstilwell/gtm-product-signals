"""Join commercial labels only after decisions are sealed."""

from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from statistics import median

from .inputs import HistoryError, connect, instant, iso, revisions, visible

DAY = timedelta(days=1)


def covered(intervals, key, start, end):
    overlapping = [
        r
        for r in intervals
        if r["scope_id"] in ("*", key) and r["start_at"] < end and r["end_at"] > start
    ]
    if any(r["status"] != "complete" for r in overlapping):
        return False
    cursor = start
    for interval in sorted(overlapping, key=lambda r: r["start_at"]):
        if interval["start_at"] > cursor:
            return False
        cursor = max(cursor, interval["end_at"])
    return cursor >= end


def _percent(count, total):
    return round(100 * count / total, 2) if total else None


def summarize(weeks, owner=None):
    slots = mature_slots = comparable = 0
    reachable = set()
    summaries = {}
    for week in weeks:
        for person, book in week["books"].items():
            if owner and person != owner:
                continue
            slots += book["slots"]
            if book["label"] != "pending":
                mature_slots += book["slots"]
            if book["label"] == "complete":
                comparable += book["slots"]
                if book["slots"]:
                    reachable.update(book["reachable"])
    for policy in ("active", "growth"):
        credited, positives, unknowns = {}, set(), set()
        selected = comparable_selected = 0
        for week in weeks:
            for row in week["labels"]:
                if row["policy"] != policy or owner and owner != row["owner"]:
                    continue
                selected += 1
                key = row["account_id"]
                if row["label"] == "positive":
                    positives.add(key)
                elif row["label"] == "unknown":
                    unknowns.add(key)
                if week["books"][row["owner"]]["label"] == "complete":
                    comparable_selected += 1
                    if row["label"] == "positive":
                        credited.setdefault(key, row["lead_days"])
        count = len(credited)
        summaries[policy] = {
            "credits": count,
            "selected": selected,
            "idle": slots - selected,
            "comparable_selected": comparable_selected,
            "precision": _percent(count, comparable_selected),
            "yield": _percent(count, comparable),
            "capture": _percent(count, len(reachable)),
            "utilization": _percent(selected, slots),
            "lead_days": median(credited.values()) if count else None,
            "bounds": [
                _percent(len(positives), mature_slots),
                _percent(len(positives | unknowns), mature_slots),
            ],
        }
    return {"slots": slots, "comparable": comparable, "reachable": len(reachable), **summaries}


def evaluate(run, folder, audit_at):
    from .engine import digest

    if run["mode"] != "replay" or digest([run["settings"], run["weeks"]]) != run["seal"]:
        raise HistoryError("Evaluation requires a sealed historical replay")
    audit = instant(audit_at)
    folder = Path(folder)
    cfg = run["settings"]
    with connect() as db:
        history = revisions(
            db,
            folder,
            "milestones",
            "transition_id",
            "transition_id opportunity_id account_id pipeline_id stage_id "
            "opportunity_type created_at milestone_at",
        )
        intervals = revisions(
            db, folder, "outcome_coverage", "scope_id start_at", "scope_id start_at end_at status"
        )
    coverage = visible(intervals, "scope_id start_at", audit)
    candidates = defaultdict(list)
    first = {}
    for row in visible(history, "transition_id", audit):
        if (
            row["pipeline_id"] != cfg.get("pipeline", "enterprise")
            or row["stage_id"] != cfg.get("stage", "qualified")
            or row["opportunity_type"] != "new"
            or row["milestone_at"] > audit
        ):
            continue
        if row["created_at"] > row["milestone_at"]:
            raise ValueError("Milestone predates opportunity")
        oid = row["opportunity_id"]
        prev = first.get(oid)
        if prev and (prev["account_id"], prev["created_at"]) != (
            row["account_id"],
            row["created_at"],
        ):
            raise HistoryError("Ambiguous opportunity attribution")
        if not prev or row["milestone_at"] < prev["milestone_at"]:
            first[oid] = row
    for row in sorted(first.values(), key=lambda r: (r["milestone_at"], r["opportunity_id"])):
        candidates[row["account_id"]].append(row)
    weeks = []
    for snapshot in run["weeks"]:
        cutoff = instant(snapshot["cutoff"])
        end = cutoff + 60 * DAY
        pending = audit < end + cfg["delay"] * DAY
        books = {
            owner: {"slots": slots, "reachable": [], "label": "pending" if pending else "complete"}
            for owner, slots in snapshot["capacity"].items()
        }
        outcomes = {}
        for account in snapshot["accounts"]:
            if account["blocked"]:
                continue
            key = account["account_id"]
            book = books[account["owner"]]
            if pending:
                outcome = {"label": "pending"}
            elif not covered(coverage, key, cutoff, end + timedelta(microseconds=1)):
                book["label"] = "unknown"
                outcome = {"label": "unknown"}
            else:
                outcome = {"label": "negative"}
                for row in candidates[key]:
                    if cutoff < row["created_at"] <= row["milestone_at"] <= end:
                        outcome = {
                            "label": "positive",
                            "opportunity": row["opportunity_id"],
                            "created": iso(row["created_at"]),
                            "qualified": iso(row["milestone_at"]),
                            "lead_days": (row["created_at"] - cutoff) / DAY,
                        }
                        book["reachable"].append(key)
                        break
            outcomes[key] = outcome
        labels = [
            {**d, **outcomes[d["account_id"]]}
            for d in snapshot["decisions"]
            if d["status"] == "selected"
        ]
        weeks.append(
            {"cutoff": snapshot["cutoff"], "labels": labels, "outcomes": outcomes, "books": books}
        )
    return {"audit": iso(audit), "seal": run["seal"], "weeks": weeks, "summary": summarize(weeks)}
