-- One row per subscriber per monthly snapshot while they're still active.
-- The label looks 30 days ahead; nothing else may look past snapshot_date.
CREATE OR REPLACE TABLE snapshots AS
WITH dates AS (
    SELECT CAST(d AS DATE) AS snapshot_date
    FROM range(DATE '2024-03-01', DATE '2024-12-02', INTERVAL 1 MONTH) t(d)  -- from March: 8 weeks of history
)
SELECT s.sub_id, d.snapshot_date
FROM subscribers s CROSS JOIN dates d
LEFT JOIN churn_events c USING (sub_id)
WHERE s.activated_on < d.snapshot_date
  AND (c.churned_at IS NULL OR c.churned_at >= d.snapshot_date);

CREATE OR REPLACE TABLE labels AS
SELECT sn.sub_id, sn.snapshot_date,
       (c.churned_at IS NOT NULL AND c.churned_at < sn.snapshot_date + INTERVAL 30 DAY) AS churn_30d
FROM snapshots sn LEFT JOIN churn_events c USING (sub_id);
