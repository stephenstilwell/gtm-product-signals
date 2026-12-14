-- Views are scoped to a decision. No outcome columns enter this connection.
CREATE OR REPLACE TEMP TABLE visible AS
WITH versions AS (
    SELECT *, max(revision) OVER (PARTITION BY source_id, event_id) AS latest
    FROM events WHERE observed_at <= getvariable('cutoff')
)
SELECT DISTINCT * EXCLUDE(latest) FROM versions WHERE revision = latest;

CREATE OR REPLACE TEMP TABLE resolved AS
WITH links AS (
    SELECT v.*, e.account_id AS linked, e.operation,
           max(e.effective_at) OVER (PARTITION BY v.source_id,v.event_id) AS last_link,
           e.effective_at
    FROM visible v LEFT JOIN edges e
      ON v.workspace_id = e.workspace_id AND e.effective_at <= v.occurred_at
    WHERE v.occurred_at >= getvariable('cutoff') - INTERVAL 28 DAY
      AND v.occurred_at < getvariable('cutoff') AND NOT v.retracted
), matches AS (
    SELECT * EXCLUDE (linked, operation, effective_at, last_link),
           min(linked) FILTER (operation='link') AS mapped_id,
           count(DISTINCT linked) FILTER (operation='link') AS mappings
    FROM links WHERE effective_at IS NOT DISTINCT FROM last_link
    GROUP BY ALL
)
SELECT * EXCLUDE(account_id), coalesce(account_id, mapped_id) AS account_id,
    CASE
        WHEN actor_type <> 'human' THEN 'actor_excluded'
        WHEN event_name NOT IN (FROM actions) THEN 'other_action'
        WHEN mappings > 1 OR account_id <> mapped_id THEN 'conflict'
        WHEN coalesce(account_id, mapped_id) IS NULL THEN 'unresolved'
        ELSE 'accepted'
    END AS reason
FROM matches;

WITH per_person AS (
    SELECT account_id, actor_id,
           count(DISTINCT occurred_at::DATE) FILTER
               (occurred_at >= getvariable('cutoff') - INTERVAL 14 DAY) AS days,
           bool_or(occurred_at < getvariable('cutoff') - INTERVAL 14 DAY) AS prior,
           count(*) FILTER (occurred_at >= getvariable('cutoff') - INTERVAL 14 DAY) AS volume,
           count(*) AS events,
           min(event_id) AS sample
    FROM resolved WHERE reason='accepted'
    GROUP BY account_id, actor_id
)
SELECT account_id, count(*) FILTER (days>0) AS recent,
       count(*) FILTER (prior) AS previous, count(*) FILTER (days>=2) AS repeat,
       sum(events)::BIGINT AS actions,
       round(100 * max(volume) / nullif(sum(volume),0),1) AS concentration,
       min(sample) AS sample
FROM per_person GROUP BY account_id ORDER BY account_id;
