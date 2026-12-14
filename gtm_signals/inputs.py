"""Read local files with a strict column allowlist and explicit UTC boundaries."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import duckdb


class HistoryError(ValueError):
    """A requested comparison lacks verifiable historical facts."""


def instant(value):
    try:
        result = datetime.fromisoformat(str(value))
    except ValueError:
        raise ValueError("Expected ISO 8601 time with UTC offset") from None
    if result.tzinfo is None:
        raise ValueError("Timestamp missing timezone")
    return result.astimezone(UTC)


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def integer(value, label):
    if not re.fullmatch(r"[0-9]+", str(value)):
        raise ValueError(f"{label} must be a nonnegative integer")
    return int(value)


def flag(value):
    if value is None or str(value).lower() in ("unknown", ""):
        return None
    if str(value).lower() not in ("true", "false"):
        raise ValueError("Expected true, false or unknown flag")
    return str(value).lower() == "true"


def rows(cursor):
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def load_table(db, folder, name, optional=False):
    files = [folder / (name + ext) for ext in (".csv", ".jsonl", ".json", ".parquet")]
    found = [f for f in files if f.is_file()]
    if not found and optional:
        return False
    if len(found) != 1:
        raise ValueError(f"Supply exactly one {name} file (CSV, JSONL, JSON or Parquet)")
    path = str(found[0].resolve())
    if any(c in path for c in "*?[]"):
        raise ValueError("Use a path without glob characters")
    if path.endswith(".csv"):
        query = "read_csv(?,header=true,all_varchar=true,strict_mode=true)"
    elif path.endswith(".parquet"):
        query = "read_parquet(?)"
    else:
        # Keep identifiers and original UTC offsets intact across JSON and CSV.
        keys = db.execute(
            "SELECT DISTINCT unnest(json_keys(json)) FROM read_json_objects(?)", [path]
        ).fetchall()
        if not keys:
            raise ValueError(f"{name}: JSON contains no records")
        columns = {key: "VARCHAR" for (key,) in keys}
        db.execute(f"CREATE TEMP TABLE raw_{name} AS FROM read_json(?,columns=?)", [path, columns])
        return True
    db.execute(f"CREATE TEMP TABLE raw_{name} AS FROM {query}", [path])
    return True


def revisions(db, folder, name, key, fields, optional=False):
    if not load_table(db, folder, name, optional):
        return []
    records = {}
    for line, row in enumerate(rows(db.execute(f"FROM raw_{name}")), 2):
        try:
            record = {field: row.get(field) for field in fields.split()}
            for field, value in record.items():
                if field.endswith("_at") or field == "cutoff":
                    record[field] = instant(value)
                elif value in (None, ""):
                    if field == "owner_id" and name == "account_state":
                        record[field] = None
                    elif field.endswith("_id") or field == "operation":
                        raise ValueError(f"Missing {field}")
                elif field.endswith("_id"):
                    record[field] = str(value)
            record["observed_at"] = instant(row["observed_at"])
            record["revision"] = integer(row.get("revision", 1), "revision")
            record["retracted"] = flag(row.get("retracted", False))
            if record["revision"] < 1 or record["retracted"] is None:
                raise ValueError("Invalid revision or retraction")
            if "start_at" in record and record["start_at"] >= record["end_at"]:
                raise ValueError("Empty coverage interval")
            identity = tuple(record[k] for k in key.split())
            version = (identity, record["revision"])
            if version in records and records[version] != record:
                raise ValueError("Conflicting versions of a logical record")
            records[version] = record
        except (KeyError, ValueError) as exc:
            raise ValueError(f"{name} row {line}: {exc}") from exc
    return list(records.values())


def visible(records, key, cutoff):
    latest = {}
    for record in records:
        if record["observed_at"] <= cutoff:
            identity = tuple(record[k] for k in key.split())
            if identity not in latest or record["revision"] > latest[identity]["revision"]:
                latest[identity] = record
    return [r for r in latest.values() if not r["retracted"]]


def connect():
    db = duckdb.connect(
        config={
            "threads": 4,
            "enable_external_access": True,
            "allow_unsigned_extensions": False,
            "autoload_known_extensions": False,
            "autoinstall_known_extensions": False,
        }
    )
    db.execute("LOAD icu")
    db.execute("SET TimeZone='UTC'")
    return db


def prepare(db, folder, settings, strict, captured):
    load_table(db, folder, "events")
    columns = {x[0] for x in db.execute("DESCRIBE raw_events").fetchall()}
    mapping = settings.get("columns", {})
    actions = settings.get("actions")
    if (
        not isinstance(actions, list)
        or not actions
        or not all(isinstance(x, str) and x for x in actions)
    ):
        raise ValueError("Provide actions as a nonempty list of meaningful event names")
    db.execute("CREATE TEMP TABLE actions(event_name VARCHAR PRIMARY KEY)")
    db.executemany("INSERT INTO actions VALUES (?)", [(x,) for x in actions])

    def field(name, default=None):
        column = mapping.get(name, name)
        if column in columns:
            return 'nullif("' + column.replace('"', '""') + "\"::VARCHAR, '')"
        if default is None:
            raise ValueError(f"events: missing {column}")
        return default

    if not any(mapping.get(k, k) in columns for k in ("account_id", "workspace_id")):
        raise ValueError("events: supply account_id or workspace_id")
    if (
        strict
        and settings.get("humans_only") is not True
        and mapping.get("actor_type", "actor_type") not in columns
    ):
        raise HistoryError("Declare actor_type or attest to a human-only export")
    for name in ("observed_at", "event_id"):
        if strict and mapping.get(name, name) not in columns:
            raise HistoryError(f"Strict replay needs {name}")
    db.execute("SET VARIABLE captured = ?", [captured])
    observed = field("observed_at", "getvariable('captured')::VARCHAR")
    is_workspace = (
        mapping.get("account_id", "account_id") not in columns
        and not strict
        and not any(folder.glob("identity_edges.*"))
    )
    account = field("workspace_id") if is_workspace else field("account_id", "NULL::VARCHAR")
    db.execute(f"""
        CREATE TEMP TABLE incoming AS SELECT
        {field("source_id", "'default'")} AS source_id,
        {field("event_id", "row_number() OVER ()::VARCHAR")} AS event_id,
        {field("actor_id")} AS actor_id,
        {account} AS account_id,
        {field("workspace_id", "NULL::VARCHAR")} AS workspace_id,
        {field("actor_type", "'human'")} AS actor_type,
        {field("event_name")} AS event_name,
        {field("occurred_at")} AS occurred,
        {observed} AS observed,
        {field("revision", "'1'")}::INTEGER AS revision,
        {field("retracted", "'false'")}::BOOLEAN AS retracted
        FROM raw_events
    """)
    bad = db.execute("""
        SELECT count(*) FROM incoming WHERE
        event_id IS NULL OR actor_id IS NULL OR source_id IS NULL OR event_name IS NULL
        OR revision IS NULL OR revision < 1 OR retracted IS NULL OR actor_type IS NULL
        OR occurred IS NULL OR observed IS NULL
        OR NOT regexp_matches(occurred,'(Z|[+-][0-9]{2}(:?[0-9]{2})?)$')
        OR NOT regexp_matches(observed,'(Z|[+-][0-9]{2}(:?[0-9]{2})?)$')
        OR length(occurred)<17 OR length(observed)<17
        OR try_cast(occurred AS TIMESTAMPTZ) IS NULL OR try_cast(observed AS TIMESTAMPTZ) IS NULL
    """).fetchone()[0]
    if bad:
        raise ValueError(
            f"events: {bad} invalid rows. Check IDs, revision and timestamps with timezone"
        )
    db.execute("""
        CREATE TEMP TABLE events AS SELECT DISTINCT * EXCLUDE(occurred,observed),
        occurred::TIMESTAMPTZ AS occurred_at, observed::TIMESTAMPTZ AS observed_at FROM incoming
    """)
    if db.execute("""SELECT 1 FROM events GROUP BY source_id,event_id,revision
                     HAVING count(*)>1 LIMIT 1""").fetchone():
        raise ValueError("events: conflicting payloads for the same ID and revision")
    count, unique = db.execute(
        "SELECT (FROM incoming SELECT count(*)), (FROM events SELECT count(*))"
    ).fetchone()
    db.execute("DROP TABLE incoming")
    db.execute("DROP TABLE raw_events")
    return {
        "input": count,
        "duplicates": count - unique,
        "workspace_only": is_workspace,
        "assumed_human": mapping.get("actor_type", "actor_type") not in columns,
        "generated_ids": mapping.get("event_id", "event_id") not in columns,
    }


def config(folder, settings):
    file = Path(folder) / "policy.json"
    result = json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() else {}
    if not isinstance(result, dict):
        raise ValueError("policy.json must be an object")
    result.update(settings or {})
    allowed = {
        "actions",
        "cutoffs",
        "columns",
        "history",
        "min_people",
        "min_growth",
        "min_repeat",
        "cooldown",
        "delay",
        "slots",
        "stage",
        "pipeline",
        "humans_only",
        "complete_from",
    }
    if set(result) - allowed:
        raise ValueError("Unexpected policy fields: " + ", ".join(sorted(set(result) - allowed)))
    if not isinstance(result.get("cutoffs", []), list):
        raise ValueError("cutoffs must be an array")
    columns = result.get("columns", {})
    if not isinstance(columns, dict) or not all(isinstance(v, str) for v in columns.values()):
        raise ValueError("columns must map field names to strings")
    if not isinstance(result.get("humans_only", False), bool):
        raise ValueError("humans_only must be a boolean")
    for field, default in (
        ("min_people", 4),
        ("min_growth", 3),
        ("min_repeat", 3),
        ("cooldown", 63),
        ("delay", 7),
    ):
        result[field] = integer(result.get(field, default), field)
    if result["cooldown"] < 60:
        raise ValueError("Cooldown must cover the 60-day attribution window")
    return result
