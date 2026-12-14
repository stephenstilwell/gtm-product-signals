# Input and output contract · v1

Run `gtm-signals fixture local/example` for complete example files. Each table may be CSV, JSON Lines, a JSON array or Parquet. Use one file per table, UTF-8, case-sensitive string IDs and ISO timestamps with UTC offsets. Use one canonical namespace per table. A decision includes facts first available by its cutoff. Preserve the original availability timestamp when correcting old facts.

## Product events

Required snapshot columns are `account_id` (or `workspace_id`), `actor_id`, `event_name` and `occurred_at`. For strict replay add stable `event_id`, `observed_at` and `actor_type` (only `human` contributes). Use `humans_only: true` in the policy only for a prefiltered export. Supply the same person key across workspaces. Unverified identities need upstream reconciliation.

Example `policy.json` for a flattened PostHog export with the workspace group projected as `group_key`. Export successful events and map the time the pipeline first knew of each event. Verify group keys, ingestion delays and anonymous IDs before a replay.

```json
{
  "actions": ["workflow_completed"],
  "columns": {"event_id": "uuid", "actor_id": "distinct_id", "workspace_id": "group_key", "event_name": "event", "occurred_at": "timestamp"},
  "history": "empty",
  "cutoffs": ["2026-06-01T09:00:00Z", "2026-06-08T09:00:00Z"],
  "min_people": 4, "min_growth": 3, "min_repeat": 3, "cooldown": 63,
  "pipeline": "enterprise", "stage": "qualified", "delay": 7
}
```

Use `identity_edges` for dated workspace mappings. Fields are `edge_id,workspace_id,account_id,effective_at,observed_at,operation`. A link or unlink replaces the previous workspace assignment at its effective instant. Conflicting simultaneous links require review. Without a mapping or account ID, snapshot mode groups by workspace only.

## Dated history

Tables use `observed_at` and optional positive integer `revision` (default 1) and boolean `retracted`. Revisions are full replacements under the same logical key. Higher revisions supersede lower versions after observation. Key fields below are listed first.

| Table | Key | Other fields besides observed_at |
|---|---|---|
| account_state | state_id | account_id, effective_at, active, self_serve, enterprise, open_opportunity, suppressed, owner_id |
| capacity | owner_id, cutoff | slots |
| coverage | scope_id, start_at | end_at, status |
| prior_reviews | review_id | account_id, reviewed_at |
| milestones | transition_id | opportunity_id, account_id, pipeline_id, stage_id, opportunity_type, created_at, milestone_at |
| outcome_coverage | scope_id, start_at | end_at, status |

Use a complete historical roster, including inactive accounts. Each state change replaces all flags (true, false or unknown) and ownership. A comparable account needs active membership at the start of the 28-day lookback, activity in the last 14 days, self-service status, a known owner, and no suppression, open deal or enterprise agreement. Export territory assignments upstream. Zero slots represents a real zero. Missing capacity excludes the affected book from allocation.

History may be `empty` (verified no prior reviews), `known` (supply prior_reviews), or `cold` (explicit simulation assumption). Warm up cold simulations before interpreting outcomes. Use only cutoffs with documented complete source coverage, including identity and state. Coverage intervals include start and exclude end. Set scope_id to an account ID or `*` for all. Only `complete` counts. Overlapping partial intervals override completeness. The CLI trusts this declaration. Reconcile it against independent source totals.

## CRM example

From HubSpot, map dated company IDs and owner IDs to account state. Resolve deal-company associations at the effective date. Export deal stage transitions and creation timestamps. Use pipeline and stage IDs in policy.json. Label newly created enterprise opportunities with opportunity_type `new`. Exclude renewals, reopened deals and automated seat adjustments. Start prospectively when the earlier roster, original assignment or stage history is incomplete. [Property history limits](https://knowledge.hubspot.com/properties/export-property-history)

Evaluate only after the 60-day window and reporting delay. Provide independent outcome coverage extending past day 60 for unselected and selected accounts alike. A gap for a common candidate removes that owner and cutoff from both comparable denominators. Pending periods never count as failures. Missing-data bounds include all mature slots. A selected-only export cannot support the coverage declaration.

## Outputs

Inspect `run.json` for typed facts, parameters, input fingerprints, independent ledgers and exceptions. `queue.csv` contains selected rows from **both** policies. Filter to one policy before handoff. `decisions.csv` includes evidence and reasons. `decisions.parquet` contains the decision fields. The seal detects changed settings or decisions before outcome evaluation. Keep `evaluation.json` and input snapshots with each audit vintage.

Exit codes are 0 for completed runs (including zero candidates), 2 for invalid input, 3 for insufficient requested history and 4 for file errors. Choose a fresh output directory on each run. Local files contain account identifiers. Keep them outside published directories.
