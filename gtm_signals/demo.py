"""Generate synthetic facts. All labels, selections and metrics come from the public engine."""

import csv
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from .engine import DAY, _population, allocate, iso
from .evaluation import evaluate, summarize

START = datetime(2026, 6, 1, 9, tzinfo=UTC)
AUDIT = "2026-08-15T09:00:00Z"


def table(folder, name, columns, records):
    with (folder / f"{name}.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream, lineterminator=os.linesep)
        writer.writerow(columns.split())
        writer.writerows(records)


def at(day):
    return iso(START + day * DAY)


def fixture(folder, gap=False):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    policy = {"actions": ["workflow_completed"], "cutoffs": [at(0), at(7)], "history": "empty"}
    (folder / "policy.json").write_text(json.dumps(policy, indent=2), encoding="utf8")
    people = {
        "Atlas": (12, 11, 2),
        "Birch": (8, 4, 4),
        "Cove": (6, 1, 5),
        "Delta": (5, 1, 1),
        "Ember": (4, 3, 3),
        "Fjord": (3, 0, 2),
    }
    events, states = [], []
    for name, (recent, prior, repeat) in people.items():
        owner = "Riley" if name in ("Ember", "Fjord") else "Morgan"
        states.append(
            [name, name, at(-40), at(-40), True, True, False, False, name == "Fjord", owner]
        )
        for count, day in [(prior, -20), (recent, -6), (repeat, -3)]:
            for index in range(count):
                moment = at(day + index % 3)
                events.append(
                    [
                        f"ev-{len(events):04}",
                        f"{name}-{index}",
                        name,
                        "human",
                        "workflow_completed",
                        moment,
                        moment,
                    ]
                )
    events.append(["late", "Cove-0", "Cove", "human", "workflow_completed", at(-2), at(1)])
    states.append(["c-open", "Cove", at(4), at(4), True, True, False, True, False, "Morgan"])
    table(
        folder,
        "events",
        "event_id actor_id account_id actor_type event_name occurred_at observed_at",
        events,
    )
    table(
        folder,
        "account_state",
        "state_id account_id effective_at observed_at active self_serve "
        "enterprise open_opportunity suppressed owner_id",
        states,
    )
    table(
        folder,
        "capacity",
        "owner_id cutoff slots observed_at",
        [
            [owner, at(day), slots, at(-1)]
            for owner, day, slots in [
                ("Morgan", 0, 2),
                ("Morgan", 7, 1),
                ("Riley", 0, 1),
                ("Riley", 7, 1),
            ]
        ],
    )
    table(
        folder,
        "milestones",
        "transition_id opportunity_id account_id pipeline_id stage_id opportunity_type "
        "created_at milestone_at observed_at",
        [
            [
                name,
                "opp-" + name,
                name,
                "enterprise",
                "qualified",
                "new",
                at(start),
                at(end),
                at(end),
            ]
            for name, start, end in [("Cove", 4, 11), ("Birch", 29, 36), ("Delta", 19, 31)]
            if not gap or name != "Delta"
        ],
    )
    cols = "scope_id start_at end_at status observed_at"
    table(
        folder,
        "coverage",
        cols,
        [["*", at(-40), at(0), "complete", at(0)], ["*", at(0), at(7), "complete", at(7)]],
    )
    coverage = [["*", at(0), at(75), "complete", AUDIT]]
    if gap:
        coverage.append(["Delta", at(0), at(75), "partial", AUDIT])
    table(folder, "outcome_coverage", cols, coverage)
    return folder


def portfolio(folder):
    """Twelve four-week snapshots. Latent demand drives both use and buying, with noise."""
    import random

    from .inputs import connect

    rng = random.Random(821)
    dates = [at(-308 + i * 28) for i in range(12)]
    policy = {"actions": ["workflow_completed"], "cutoffs": dates, "history": "cold"}
    (folder / "policy.json").write_text(json.dumps(policy, indent=2), encoding="utf8")
    owners = ["Morgan", "Riley", "Avery", "Sam", "Parker", "Jules", "Blair", "Lee"]
    states, milestones, activity = [], [], []
    prefixes = "Amber Cedar Falcon Harbor Marble Pine Quartz Redwood Solar Vista".split()
    suffixes = "Labs Systems Studio Tech Works Signal Media Networks Capital Creative".split()
    for i in range(1500):
        name = f"{prefixes[i % 10]} {suffixes[i // 10 % 10]} {i // 100 + 1:02}"
        owner = owners[rng.randrange(8)]
        initial = [True, True, False, False, i % 37 == 0, owner]
        states.append([name, name, at(-400), at(-400), *initial])
        size = rng.randint(3, 21)
        need = rng.random()
        bought = False
        for month in range(12):
            day = -308 + month * 28
            trend = rng.random()
            for half in (0, 1):
                frequency = 0.15 + rng.random() * 0.5 + need * 0.16 + half * trend * 0.22
                people = min(size, int(size * frequency))
                activity.append([name, day - 28 + half * 14, people, rng.randint(1, 8)])
            if not bought and rng.random() < (0.002 + need**3 * 0.028 + trend**4 * 0.015):
                created = day + rng.randint(1, 26)
                qualified = created + rng.randint(2, 36)
                milestones.append(
                    [
                        name,
                        f"opp-{i}",
                        name,
                        "enterprise",
                        "qualified",
                        "new",
                        at(created),
                        at(qualified),
                        at(qualified),
                    ]
                )
                states.append(
                    [
                        name + "-deal",
                        name,
                        at(created),
                        at(created),
                        True,
                        True,
                        False,
                        True,
                        False,
                        owner,
                    ]
                )
                bought = True
    with connect() as db:
        db.execute("CREATE TABLE periods(company VARCHAR, offset_day INT, people INT, actions INT)")
        # Bulk import for generation only. All subsequent scans use the public file contract.
        table(folder, "periods", "company offset_day people actions", activity)
        db.execute(
            "INSERT INTO periods SELECT * FROM read_csv(?,header=true)",
            [str(folder / "periods.csv")],
        )
        db.execute(
            """COPY (
            SELECT company || '/' || offset_day || '/' || person || '/' || n AS event_id,
                company || '/' || person AS actor_id, company AS account_id, 'human' AS actor_type,
                'workflow_completed' AS event_name,
                TIMESTAMPTZ '2026-06-01 09:00:00+00' +
                  (offset_day + (person * 3 + n) % 14) * INTERVAL 1 DAY AS occurred_at,
                occurred_at AS observed_at
            FROM periods, range(people) p(person), range(actions) seq(n)
        ) TO ? (FORMAT PARQUET)""",
            [str(folder / "events.parquet")],
        )
    table(
        folder,
        "account_state",
        "state_id account_id effective_at observed_at active self_serve "
        "enterprise open_opportunity suppressed owner_id",
        states,
    )
    table(
        folder,
        "milestones",
        "transition_id opportunity_id account_id pipeline_id stage_id opportunity_type "
        "created_at milestone_at observed_at",
        milestones,
    )
    table(
        folder,
        "capacity",
        "owner_id cutoff slots observed_at",
        [[o, d, 5, d] for d in dates for o in owners],
    )
    cols = "scope_id start_at end_at status observed_at"
    table(
        folder,
        "coverage",
        cols,
        [["*", at(-336 + i * 28), d, "complete", d] for i, d in enumerate(dates)],
    )
    table(folder, "outcome_coverage", cols, [["*", at(-400), at(75), "complete", AUDIT]])


def scenario(run, result):
    weeks = []
    for index, (week, labels) in enumerate(zip(run["weeks"], result["weeks"])):
        metrics = {}
        for owner in [None, *week["capacity"]]:
            metrics[owner or "All"] = summarize(result["weeks"][: index + 1], owner)
        weeks.append(
            {**week, "outcomes": labels["outcomes"], "books": labels["books"], "metrics": metrics}
        )
    return {"weeks": weeks, "audit": result["audit"], "seal": run["seal"]}


def demo_data(folder, large=False):
    if large:
        portfolio(folder)
    else:
        fixture(folder)
    data = _population(folder, None, True)
    scenarios = {}
    for slots in [5, 10, 20] if large else [1, 2, 3, 4]:
        overrides = (
            {w["cutoff"]: dict.fromkeys(w["capacity"], slots) for w in data[1]}
            if large
            else {at(0): {"Morgan": slots}}
        )
        run = allocate(data, overrides)
        scenarios[str(slots)] = scenario(run, evaluate(run, folder, AUDIT))
        if not large:
            gap = fixture(folder / "gap", True)
            scenarios[f"{slots}-gap"] = scenario(run, evaluate(run, gap, AUDIT))
    return scenarios
