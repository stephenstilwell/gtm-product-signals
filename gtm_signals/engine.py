"""Reconstruction and capacity allocation. Outcome reads live in evaluation.py."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from .evaluation import covered
from .inputs import (
    HistoryError,
    config,
    connect,
    flag,
    instant,
    integer,
    iso,
    prepare,
    revisions,
    rows,
    visible,
)

SQL = Path(__file__).with_name("features.sql").read_text(encoding="utf8")
POLICIES = ("active", "growth")
DAY = timedelta(days=1)
STATE = "state_id account_id effective_at active self_serve enterprise open_opportunity suppressed owner_id"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _features(db, edges, cutoff):
    db.execute("SET VARIABLE cutoff = ?", [cutoff])
    db.execute("""CREATE OR REPLACE TEMP TABLE edges(
        workspace_id VARCHAR, account_id VARCHAR, effective_at TIMESTAMPTZ, operation VARCHAR)""")
    active = visible(edges, "edge_id", cutoff)
    if active:
        db.executemany(
            "INSERT INTO edges VALUES (?,?,?,?)",
            [
                (e["workspace_id"], e["account_id"], e["effective_at"], e["operation"])
                for e in active
            ],
        )
    data = rows(db.execute(SQL))
    quality = dict(
        db.execute(
            "SELECT reason,count(*) FROM resolved GROUP BY reason ORDER BY reason"
        ).fetchall()
    )
    conflicts = {
        r[0]
        for r in db.execute(
            "SELECT DISTINCT account_id FROM resolved WHERE reason='conflict'"
        ).fetchall()
    }
    unresolved = rows(
        db.execute("""
        SELECT workspace_id, reason, count(*) AS events, count(DISTINCT actor_id) AS people
        FROM resolved WHERE reason IN ('unresolved','conflict')
        GROUP BY ALL ORDER BY people DESC, workspace_id, reason""")
    )
    return {r["account_id"]: r for r in data}, quality, conflicts, unresolved


def _state(records, cutoff):
    accounts = {}
    for row in sorted(
        visible(records, "state_id", cutoff),
        key=lambda r: (r["effective_at"], r["observed_at"], r["state_id"]),
    ):
        if row["effective_at"] > cutoff:
            continue
        key = row["account_id"]
        old = accounts.get(key)
        if (
            old
            and old["effective_at"] == row["effective_at"]
            and old["observed_at"] == row["observed_at"]
        ):
            raise ValueError("Conflicting simultaneous account states")
        accounts[key] = row
    return accounts


def _gate(state):
    if state is None:
        return "no_state"
    for name, expected in (
        ("active", True),
        ("enterprise", False),
        ("open_opportunity", False),
        ("suppressed", False),
        ("self_serve", True),
    ):
        value = flag(state[name])
        if value is None:
            return "unknown_state"
        if value != expected:
            return {"active": "inactive", "self_serve": "not_self_serve"}.get(name, name)
    return None


def _population(folder, settings, strict):
    folder = Path(folder)
    policy = config(folder, settings)
    dates = sorted({instant(t) for t in policy.get("cutoffs", [])})
    if not dates:
        raise ValueError("Specify cutoffs in policy.json or pass a review date")
    if strict and policy.get("history") not in ("empty", "known", "cold"):
        raise HistoryError("Declare history as empty, known or cold")
    snapshots = []
    with connect() as db:
        quality = prepare(db, folder, policy, strict, dates[-1])
        edges = revisions(
            db,
            folder,
            "identity_edges",
            "edge_id",
            "edge_id workspace_id account_id effective_at operation",
            True,
        )
        if any(e["operation"] not in ("link", "unlink") for e in edges):
            raise ValueError("Expected link or unlink")
        states = revisions(db, folder, "account_state", "state_id", STATE, not strict)
        if quality["workspace_only"] and states:
            raise ValueError(
                "Provide identity_edges before joining workspace IDs to an account roster"
            )
        budgets = revisions(
            db, folder, "capacity", "owner_id cutoff", "owner_id cutoff slots", not strict
        )
        coverage = revisions(
            db,
            folder,
            "coverage",
            "scope_id start_at",
            "scope_id start_at end_at status",
            not strict,
        )
        reviews = revisions(
            db,
            folder,
            "prior_reviews",
            "review_id",
            "review_id account_id reviewed_at",
            policy.get("history") != "known",
        )
        for cutoff in dates:
            facts, counts, conflicts, unresolved = _features(db, edges, cutoff)
            accounts = _state(states, cutoff)
            roster = _state(states, cutoff - 28 * DAY)
            capacities = {
                r["owner_id"]: integer(r["slots"], "slots")
                for r in visible(budgets, "owner_id cutoff", cutoff)
                if r["cutoff"] == cutoff
            }
            intervals = visible(coverage, "scope_id start_at", cutoff)
            if strict and (not accounts or not capacities or not intervals):
                raise HistoryError(f"Missing dated roster, capacity or coverage at {iso(cutoff)}")
            if not strict and not accounts:
                capacities = {"Research": integer(policy.get("slots", 10), "slots")}
            people = []
            for key in sorted(set(facts) | set(accounts)):
                state = accounts.get(key)
                owner = state["owner_id"] if state else None
                reason = _gate(state)
                if not strict and not accounts:
                    reason, owner = None, "Research"
                feature = facts.get(
                    key,
                    {
                        "account_id": key,
                        "recent": 0,
                        "previous": 0,
                        "repeat": 0,
                        "actions": 0,
                        "concentration": None,
                        "sample": None,
                    },
                )
                complete = covered(intervals, key, cutoff - 28 * DAY, cutoff)
                if not strict and policy.get("complete_from"):
                    complete = instant(policy["complete_from"]) <= cutoff - 28 * DAY
                if strict and (key not in roster or flag(roster[key]["active"]) is not True):
                    complete = False
                if key in conflicts:
                    reason = "identity_conflict"
                if strict and not complete:
                    reason = reason or "incomplete_history"
                if not feature["recent"]:
                    reason = reason or "no_activity"
                if not owner:
                    reason = reason or "no_owner"
                if owner not in capacities:
                    reason = reason or "missing_budget"
                if not complete:
                    feature["previous"] = None
                growth = feature["recent"] - feature["previous"] if complete else None
                checks = {
                    "breadth_met": feature["recent"] >= policy["min_people"],
                    "growth_met": complete and growth >= policy["min_growth"],
                    "repeat_met": feature["repeat"] >= policy["min_repeat"],
                }
                people.append(
                    {
                        **feature,
                        "owner": owner,
                        "growth": growth,
                        **checks,
                        "growing": all(checks.values()),
                        "blocked": reason,
                    }
                )
            if strict and people and all(a["blocked"] == "incomplete_history" for a in people):
                raise HistoryError("No accounts have complete history for this cutoff")
            snapshots.append(
                {
                    "cutoff": iso(cutoff),
                    "capacity": dict(sorted(capacities.items())),
                    "accounts": people,
                    "quality": counts,
                    "unresolved": unresolved,
                }
            )
    seeds = {}
    for row in visible(reviews, "review_id", dates[0]):
        when = row["reviewed_at"]
        if when < dates[0]:
            key = row["account_id"]
            seeds[key] = max(seeds.get(key, when), when)
    return policy, snapshots, quality, seeds


def _rank(account, policy):
    primary = policy == "growth" and account["growing"]
    return (
        not primary,
        -account["growth"] if primary else 0,
        -account["recent"],
        account["account_id"],
    )


def allocate(population, overrides=None):
    """Replay a fresh scenario from immutable measurements with independent cooldowns."""
    config_data, snapshots, quality, seeds = population
    until = {p: {k: t + config_data["cooldown"] * DAY for k, t in seeds.items()} for p in POLICIES}
    policy_key = digest({k: v for k, v in config_data.items() if k not in ("columns", "cutoffs")})
    weeks = []
    for snapshot in snapshots:
        date = snapshot["cutoff"]
        cutoff = instant(date)
        budgets = dict(snapshot["capacity"])
        for owner, slots in (overrides or {}).get(date, {}).items():
            if owner not in budgets:
                raise ValueError("Cannot override an unknown owner")
            budgets[owner] = integer(slots, "slots")
        decisions = []
        for policy in POLICIES:
            rank = {}
            for account in sorted(snapshot["accounts"], key=lambda a: _rank(a, policy)):
                key, owner = account["account_id"], account["owner"]
                reason = account["blocked"]
                expiry = until[policy].get(key)
                position = None
                if reason:
                    status = "excluded"
                elif expiry and cutoff < expiry:
                    status = reason = "cooldown"
                else:
                    position = rank[owner] = rank.get(owner, 0) + 1
                    if position > budgets[owner]:
                        status, reason = "capacity_cut", "below_owner_cutoff"
                    else:
                        status = "selected"
                        reason = (
                            "breadth"
                            if policy == "active"
                            else ("growing_team" if account["growing"] else "fallback")
                        )
                        expiry = until[policy][key] = cutoff + config_data["cooldown"] * DAY
                decision = {
                    "policy": policy,
                    "account_id": key,
                    "owner": owner,
                    "rank": position,
                    "slots": budgets.get(owner),
                    "status": status,
                    "reason": reason,
                    "until": iso(expiry) if expiry and expiry > cutoff else None,
                }
                decision["id"] = digest([date, account, decision, policy_key])[:24]
                decisions.append(decision)
        weeks.append({**snapshot, "capacity": budgets, "decisions": decisions})
    return {
        "version": 1,
        "mode": "replay",
        "settings": config_data,
        "quality": quality,
        "weeks": weeks,
        "seal": digest([config_data, weeks]),
    }


def replay(folder, settings=None, overrides=None):
    return allocate(_population(folder, settings, True), overrides)


def review(folder, cutoff, settings=None):
    result = allocate(_population(folder, {**(settings or {}), "cutoffs": [cutoff]}, False))
    result["mode"] = "review"
    return result


def inspect_inputs(folder, cutoff, settings=None):
    report = review(folder, cutoff, settings)
    week = report["weeks"][0]
    return {
        **report["quality"],
        "cutoff": week["cutoff"],
        "events": week["quality"],
        "accounts": len(week["accounts"]),
        "unresolved": week["unresolved"],
    }
