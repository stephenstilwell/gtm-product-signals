import csv
import json
import os

import duckdb
import pytest

from gtm_signals import evaluate, inspect_inputs, replay, review
from gtm_signals.cli import main
from gtm_signals.demo import AUDIT, at, fixture
from gtm_signals.inputs import HistoryError


@pytest.fixture
def data(tmp_path):
    return fixture(tmp_path)


def append(data, name, *values):
    with (data / f"{name}.csv").open("a", newline="", encoding="utf8") as f:
        csv.writer(f, lineterminator=os.linesep).writerow(values)


def selected(run, index, policy):
    return [
        r["account_id"]
        for r in run["weeks"][index]["decisions"]
        if r["policy"] == policy and r["status"] == "selected"
    ]


def test_oracle(data):
    run = replay(data)
    assert [
        (a["account_id"], a["recent"], a["previous"], a["repeat"])
        for a in run["weeks"][0]["accounts"]
    ] == [
        ("Atlas", 12, 11, 2),
        ("Birch", 8, 4, 4),
        ("Cove", 6, 1, 5),
        ("Delta", 5, 1, 1),
        ("Ember", 4, 3, 3),
        ("Fjord", 3, 0, 2),
    ]
    assert selected(run, 0, "active") == ["Atlas", "Birch", "Ember"]
    assert selected(run, 0, "growth") == ["Cove", "Birch", "Ember"]
    assert selected(run, 1, "active") == ["Delta"]
    assert selected(run, 1, "growth") == ["Atlas"]
    reasons = {d["account_id"]: d["reason"] for d in run["weeks"][1]["decisions"]}
    assert reasons["Ember"] == "cooldown"
    assert reasons["Cove"] == "open_opportunity"
    assert reasons["Fjord"] == "suppressed"
    summary = evaluate(run, data, AUDIT)["summary"]
    assert (summary["slots"], summary["comparable"], summary["reachable"]) == (5, 5, 3)
    for policy, lead in [("active", 20.5), ("growth", 16.5)]:
        assert summary[policy] == {
            "credits": 2,
            "selected": 4,
            "idle": 1,
            "comparable_selected": 4,
            "precision": 50,
            "yield": 40,
            "capture": 66.67,
            "utilization": 80,
            "lead_days": lead,
            "bounds": [40, 40],
        }


def test_capacity(data):
    run = replay(data, overrides={at(0): {"Morgan": 3}})
    summary = evaluate(run, data, AUDIT)["summary"]
    for policy in ("active", "growth"):
        assert selected(run, 1, policy) == ["Delta"]
        assert summary[policy]["yield"] == 50
        assert summary[policy]["credits"] == 3
        assert summary[policy]["idle"] == 1
    assert summary["slots"] == 6
    zero = replay(data, overrides={at(0): {"Riley": 0, "Morgan": 0}})
    assert not selected(zero, 0, "growth")
    assert "Ember" in selected(zero, 1, "active")


def test_gap_and_pending(data):
    run = replay(data)
    assert evaluate(run, data, at(68))["summary"]["comparable"] == 0
    append(data, "outcome_coverage", "*", at(-1), at(67), "complete", at(67))
    early = evaluate(run, data, at(68))
    assert early["summary"]["comparable"] == 3
    assert early["summary"]["growth"]["credits"] == 2
    assert all(row["label"] == "pending" for row in early["weeks"][1]["labels"])
    fixture(data, gap=True)
    summary = evaluate(run, data, AUDIT)["summary"]
    assert summary["comparable"] == 2
    assert summary["active"]["bounds"] == [20, 40]
    assert summary["growth"]["bounds"] == [40, 40]
    assert summary["growth"]["credits"] == 0


def test_late_state_and_event(data):
    before = replay(data)
    append(
        data,
        "account_state",
        "later",
        "Atlas",
        at(-4),
        at(1),
        True,
        True,
        True,
        False,
        False,
        "Riley",
    )
    append(data, "events", "extra", "new", "Cove", "human", "workflow_completed", at(-2), at(2))
    after = replay(data)
    assert before["weeks"][0] == after["weeks"][0]
    assert after["weeks"][1]["accounts"][0]["blocked"] == "enterprise"
    assert after["weeks"][1]["accounts"][2]["recent"] == 7
    assert before["weeks"][1]["accounts"][2]["recent"] == 6


def test_transfer_and_missing_budget(data):
    append(
        data,
        "account_state",
        "transfer",
        "Atlas",
        at(1),
        at(1),
        True,
        True,
        False,
        False,
        False,
        "Riley",
    )
    append(
        data,
        "account_state",
        "missing",
        "Delta",
        at(1),
        at(1),
        True,
        True,
        False,
        False,
        False,
        "Sam",
    )
    week = replay(data)["weeks"][1]
    by_key = {(d["account_id"], d["policy"]): d for d in week["decisions"]}
    assert by_key["Atlas", "active"]["reason"] == "cooldown"
    assert by_key["Atlas", "growth"]["status"] == "selected"
    assert by_key["Delta", "growth"]["reason"] == "missing_budget"


def test_leakage_and_seal(data):
    run = replay(data)
    (data / "milestones.csv").unlink()
    path = data / "events.csv"
    lines = path.read_text().splitlines()
    path.write_text(
        lines[0]
        + ",will_buy\n"
        + "\n".join(r + "," + str("Cove" in r) for r in reversed(lines[1:]))
    )
    assert replay(data) == run
    run["weeks"][0]["decisions"][0]["status"] = "changed"
    with pytest.raises(HistoryError):
        evaluate(run, data, AUDIT)


def test_existing_reopened_and_duplicate(data):
    for i, (oid, kind, created, qualified) in enumerate(
        [
            ("old", "new", -2, 10),
            ("automatic", "expansion", 10, 11),
            ("old", "reopened", 9, 20),
            ("late", "new", 7, 61),
            ("valid", "new", 3, 60),
            ("valid", "new", 3, 60),
            ("second", "new", 4, 60),
        ]
    ):
        append(
            data,
            "milestones",
            str(i),
            oid,
            "Atlas",
            "enterprise",
            "qualified",
            kind,
            at(created),
            at(qualified),
            at(qualified),
        )
    report = evaluate(replay(data), data, AUDIT)
    assert report["weeks"][0]["outcomes"]["Atlas"]["opportunity"] == "second"
    assert report["summary"]["active"]["credits"] == 3
    assert report["weeks"][1]["outcomes"]["Atlas"]["label"] == "negative"


def test_first_day(tmp_path):
    events = tmp_path / "events.csv"
    events.write_text(
        "account_id,actor_id,event_name,occurred_at\n001,alice,click," + at(-1) + "\n"
    )
    settings = {"actions": ["click"]}
    report = review(tmp_path, at(0), settings)
    row = report["weeks"][0]["accounts"][0]
    assert row["account_id"] == "001" and row["growth"] is None
    settings["complete_from"] = at(-28)
    assert review(tmp_path, at(0), settings)["weeks"][0]["accounts"][0]["growth"] == 1
    with pytest.raises(HistoryError):
        replay(tmp_path, {**settings, "cutoffs": [at(0)], "history": "empty"})
    events.write_text(events.read_text().replace("Z", ""))
    with pytest.raises(ValueError, match="timezone"):
        review(tmp_path, at(0), settings)


def test_workspace_mapping_and_duplicates(tmp_path):
    path = tmp_path / "events.csv"
    path.write_text("event_id,workspace_id,actor_id,event_name,occurred_at,actor_type\n")
    for key, workspace, kind in [
        ("e1", "A", "human"),
        ("e1", "A", "human"),
        ("e2", "B", "human"),
        ("e3", "A", "service"),
        ("e4", "C", "human"),
    ]:
        append(tmp_path, "events", key, workspace, "p01", "run", at(-2), kind)
    (tmp_path / "identity_edges.csv").write_text(
        "edge_id,workspace_id,account_id,effective_at,observed_at,operation\n"
    )
    for w in "AB":
        append(tmp_path, "identity_edges", w, w, "001", at(-20), at(-10), "link")
    settings = {"actions": ["run"]}
    info = inspect_inputs(tmp_path, at(0), settings)
    assert info["duplicates"] == 1
    assert info["events"] == {"accepted": 2, "actor_excluded": 1, "unresolved": 1}
    assert review(tmp_path, at(0), settings)["weeks"][0]["accounts"][0]["recent"] == 1
    append(tmp_path, "identity_edges", "X", "A", "002", at(-20), at(1), "link")
    assert inspect_inputs(tmp_path, at(0), settings) == info
    assert inspect_inputs(tmp_path, at(2), settings)["events"]["conflict"] == 1


def test_cli_and_safe_export(data, capsys):
    out = data / "run"
    assert main(["replay", str(data), "-o", str(out)]) == 0
    stored = json.loads((out / "run.json").read_text())
    assert "events.csv" in stored.pop("input_hashes")
    assert stored == replay(data)
    assert main(["replay", str(data), "-o", str(out)]) == 4
    assert (
        main(
            [
                "evaluate",
                str(data),
                "--run",
                str(out / "run.json"),
                "--audit",
                AUDIT,
                "-o",
                str(data / "eval"),
            ]
        )
        == 0
    )
    assert json.loads((data / "eval/evaluation.json").read_text())["summary"]["slots"] == 5
    assert main(["inspect", str(data), "--cutoff", "bad"]) == 2
    assert main(["replay", str(data), "-o", str(out / "new")]) == 0
    append(
        data,
        "events",
        "unsafe",
        "attacker",
        "=<script>",
        "human",
        "workflow_completed",
        at(-1),
        at(-1),
    )
    local = data / "review"
    assert main(["review", str(data), "--cutoff", at(0), "-o", str(local)]) == 0
    assert "'=<script>" in (local / "decisions.csv").read_text()
    assert "<script>" not in (local / "report.html").read_text()


@pytest.mark.parametrize("ext", ["jsonl", "parquet"])
def test_posthog_mapping(data, ext):
    reference = replay(data)
    source = data / "events.csv"
    fmt = "JSON" if ext == "jsonl" else "PARQUET"
    with duckdb.connect() as con:
        con.execute(
            f"""COPY (SELECT * RENAME (event_id AS uuid, event_name AS event,
            actor_id AS distinct_id, occurred_at AS timestamp, account_id AS group_key)
            FROM read_csv($input_path,all_varchar=true)) TO $output_path (FORMAT {fmt})""",
            {"input_path": str(source), "output_path": str(data / ("events." + ext))},
        )
    source.unlink()
    report = replay(
        data,
        {
            "columns": {
                "event_id": "uuid",
                "event_name": "event",
                "actor_id": "distinct_id",
                "occurred_at": "timestamp",
                "account_id": "group_key",
            }
        },
    )
    assert reference["weeks"] == report["weeks"]


def test_revision_time_and_expiry(data):
    path = data / "events.csv"
    lines = path.read_text().splitlines()
    path.write_text(
        lines[0] + ",revision,retracted\n" + "\n".join(row + ",1,false" for row in lines[1:]) + "\n"
    )
    before = replay(data)
    row = lines[1].split(",")
    row[-1] = at(1)
    append(data, "events", *row, 2, True)
    after = replay(data)
    assert before["weeks"][0] == after["weeks"][0]
    assert after["weeks"][1]["accounts"][0]["previous"] == 10
    (data / "prior_reviews.csv").write_text("review_id,account_id,reviewed_at,observed_at\n")
    append(data, "prior_reviews", "review-1", "Atlas", at(-63), at(-63))
    append(data, "prior_reviews", "review-2", "Birch", at(-62), at(-62))
    assert selected(replay(data, {"history": "known"}), 0, "active") == ["Atlas", "Cove", "Ember"]


def test_workspace_only_and_ties(tmp_path):
    (tmp_path / "events.csv").write_text("workspace_id,actor_id,event_name,occurred_at\n")
    for name in ["Z", "B", "A"]:
        append(tmp_path, "events", name, "x", "done", at(-14))
    append(tmp_path, "events", "Z", "y", "done", at(0))
    settings = {"actions": ["done"], "slots": 2}
    run = review(tmp_path, at(0), settings)
    assert selected(run, 0, "active") == ["A", "B"]
    assert run["quality"]["workspace_only"]
    assert not selected(review(tmp_path, at(0), {"actions": ["unknown"]}), 0, "active")


def test_strict_history_failure(data):
    (data / "coverage.csv").write_text("scope_id,start_at,end_at,status,observed_at\n")
    assert main(["replay", str(data), "-o", str(data / "output")]) == 3
    assert not (data / "output").exists()


def test_conflicting_versions_and_unknown_owner(data):
    append(
        data,
        "account_state",
        "noowner",
        "Atlas",
        at(-2),
        at(-1),
        True,
        True,
        False,
        False,
        False,
        None,
    )
    assert replay(data)["weeks"][0]["accounts"][0]["blocked"] == "no_owner"
    append(data, "events", "late", "x", "Atlas", "human", "workflow_completed", at(-4), at(-2))
    with pytest.raises(ValueError, match="conflicting"):
        replay(data)


def test_exact_followup_and_no_denominator(data):
    run = replay(data)
    summary = evaluate(run, data, at(7))["summary"]
    assert summary["active"]["yield"] is None
    append(
        data,
        "milestones",
        "last",
        "last",
        "Atlas",
        "enterprise",
        "qualified",
        "new",
        at(1),
        at(60),
        at(60),
    )
    assert evaluate(run, data, AUDIT)["summary"]["active"]["credits"] == 3
    run["settings"]["delay"] = 0
    with pytest.raises(HistoryError):
        evaluate(run, data, AUDIT)
