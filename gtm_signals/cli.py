"""Command-line interface. Runs are immutable directories committed by rename."""

import argparse
import csv
import json
import sys
from hashlib import file_digest, sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from . import evaluate, inspect_inputs, replay, review
from .demo import fixture
from .inputs import HistoryError
from .site import build


def cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_report(path, data):
    records = []
    for week in data["weeks"]:
        facts = {r["account_id"]: r for r in week["accounts"]}
        for decision in week["decisions"]:
            row = facts[decision["account_id"]]
            records.append({"cutoff": week["cutoff"], **decision, **row})
    headers = list(records[0]) if records else ["cutoff", "policy", "account_id", "status"]
    for name in ("decisions", "queue"):
        with (path / f"{name}.csv").open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            for row in records:
                if name == "decisions" or row["status"] == "selected":
                    writer.writerow([cell(row[k]) for k in headers])
    if records:
        with duckdb.connect() as db:
            db.execute(
                """COPY (
                SELECT w.cutoff AS cutoff, d.* FROM read_json_auto($source, maximum_object_size=268435456) r,
                unnest(r.weeks) t(w), unnest(w.decisions) u(d)
            ) TO $destination (FORMAT PARQUET)""",
                {"source": str(path / "run.json"), "destination": str(path / "decisions.parquet")},
            )
    columns = [
        "cutoff",
        "account_id",
        "owner",
        "policy",
        "status",
        "reason",
        "recent",
        "previous",
        "repeat",
        "growth",
        "rank",
        "slots",
        "until",
        "sample",
    ]

    def record(row):
        fields = "".join(
            "<td>" + escape(str(row[k] if row[k] is not None else "—")) + "</td>" for k in columns
        )
        return "<tr>" + fields + "</tr>"

    title = "Product research list" if data["mode"] == "review" else "Historical replay"
    notes = []
    if data["quality"]["workspace_only"]:
        title = "Workspace research list"
        notes.append("IDs represent workspaces. Resolve companies before commercial use.")
    if data["quality"]["assumed_human"]:
        notes.append("Actor types absent. Counts assume each actor represents a person.")
    if data["quality"]["generated_ids"]:
        notes.append("Event IDs absent. Row IDs are temporary and duplicates cannot be verified.")
    if any(r["growth"] is None for r in records):
        notes.append("Growth withheld for incomplete or unverified periods.")
    if data["settings"].get("history") == "cold":
        notes.append("Cold start. Prior reviews are unknown.")
    with (path / "report.html").open("w", encoding="utf8") as out:
        out.write(
            f"""<!doctype html><meta charset="utf-8"><title>{title}</title>
        <style>body{{font:14px system-ui;color:#171a29;padding:2rem}}table{{border-collapse:collapse}}
        th,td{{text-align:left;padding:9px;border-bottom:1px solid #dedee8;white-space:nowrap}}
        th{{background:#eeeefa;position:sticky;top:0}}tr:hover{{background:#f6f6ff}}</style>
        <h1>{title}</h1><p>{" ".join(notes)}</p><p>Verify ownership and open deals before outreach. A dash indicates unavailable data.
        Active people and repeat contributors use the most recent 14 days. Compare with the prior 14 days.</p>
        <p>{len(records)} decisions · {data["quality"]["duplicates"]} duplicate events removed</p>
        <table><tr>"""
            + "".join(f"<th>{k}</th>" for k in columns)
            + "</tr>"
        )
        for row in records:
            out.write(record(row))
        out.write("</table>")
    with (path / "unresolved.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["cutoff", "workspace_id", "reason", "events", "people"])
        for week in data["weeks"]:
            for item in week["unresolved"]:
                writer.writerow(
                    [
                        week["cutoff"],
                        cell(item["workspace_id"]),
                        item["reason"],
                        item["events"],
                        item["people"],
                    ]
                )


def publish(folder, data, name):
    folder.parent.mkdir(parents=True, exist_ok=True)
    if folder.exists():
        raise FileExistsError("Choose a fresh output directory")
    with TemporaryDirectory(dir=folder.parent) as parent:
        stage = Path(parent) / "output"
        stage.mkdir()
        (stage / name).write_text(json.dumps(data, sort_keys=True), encoding="utf8")
        if name == "run.json":
            write_report(stage, data)
        manifest = {p.name: sha256(p.read_bytes()).hexdigest() for p in stage.iterdir()}
        (stage / "checksums.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
        stage.rename(folder)


def execute(args):
    path = args.folder
    if args.command in ("demo", "fixture"):
        if path.exists():
            raise FileExistsError("Choose a fresh directory")
        if args.command == "demo":
            build(path)
        else:
            fixture(path)
        return {"created": str(path)}
    if args.command == "evaluate":
        run = json.loads(args.run.read_text(encoding="utf8"))
        report = evaluate(run, path, args.audit)
        publish(args.output, report, "evaluation.json")
        return report["summary"]
    if args.command in ("review", "inspect"):
        settings = {"actions": args.action} if args.action else {}
        if args.complete_from:
            settings["complete_from"] = args.complete_from
        if args.command == "inspect":
            return inspect_inputs(path, args.cutoff, settings)
        data = review(path, args.cutoff, settings)
    else:
        data = replay(path)
    source_tables = {
        "policy",
        "events",
        "identity_edges",
        "account_state",
        "capacity",
        "coverage",
        "prior_reviews",
    }
    data["input_hashes"] = {}
    for source in path.iterdir():
        if source.stem in source_tables and source.suffix in {
            ".csv",
            ".parquet",
            ".jsonl",
            ".json",
        }:
            with source.open("rb") as stream:
                data["input_hashes"][source.name] = file_digest(stream, "sha256").hexdigest()
    publish(args.output, data, "run.json")
    return {
        "mode": data["mode"],
        "seal": data["seal"],
        "output": str(args.output),
        "selected": sum(d["status"] == "selected" for w in data["weeks"] for d in w["decisions"]),
        "quality": data["quality"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gtm-signals")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "review", "replay", "evaluate", "demo", "fixture"):
        command = sub.add_parser(name)
        command.add_argument("folder", type=Path)
        if name in ("inspect", "review"):
            command.add_argument("--cutoff", required=True)
            command.add_argument("--action", action="append")
            command.add_argument(
                "--complete-from", help="Attest to full event coverage since this timestamp"
            )
        if name in ("review", "replay", "evaluate"):
            command.add_argument("--output", "-o", type=Path, required=True)
        if name == "evaluate":
            command.add_argument("--run", type=Path, required=True)
            command.add_argument("--audit", required=True)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(execute(args)))
        return 0
    except (ValueError, OSError, duckdb.Error, KeyError) as exc:
        code = 3 if isinstance(exc, HistoryError) else 4 if isinstance(exc, OSError) else 2
        message = (
            "Invalid data or schema. Check the mapped columns and types."
            if isinstance(exc, duckdb.Error)
            else str(exc)
        )
        print(json.dumps({"code": code, "error": message}), file=sys.stderr)
        return code


if __name__ == "__main__":
    sys.exit(main())
