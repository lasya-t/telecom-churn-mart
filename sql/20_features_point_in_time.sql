-- Every feature only uses rows dated strictly before snapshot_date.
CREATE OR REPLACE TABLE features_pit AS
WITH usage AS (
    SELECT sn.sub_id, sn.snapshot_date,
           sum(u.data_gb) FILTER (WHERE u.week_start >= sn.snapshot_date - INTERVAL 28 DAY) AS gb_last_4w,
           sum(u.data_gb) FILTER (WHERE u.week_start <  sn.snapshot_date - INTERVAL 28 DAY
                                    AND u.week_start >= sn.snapshot_date - INTERVAL 56 DAY) AS gb_prev_4w
    FROM snapshots sn JOIN usage_weekly u ON u.sub_id = sn.sub_id AND u.week_start < sn.snapshot_date
    GROUP BY ALL
), tix AS (
    SELECT sn.sub_id, sn.snapshot_date,
           count(*) FILTER (WHERE t.opened_at >= sn.snapshot_date - INTERVAL 30 DAY
                              AND t.category <> 'cancellation') AS tickets_30d,
           count(*) FILTER (WHERE t.opened_at >= sn.snapshot_date - INTERVAL 60 DAY AND NOT t.resolved) AS unresolved_60d,
           count(*) FILTER (WHERE t.category = 'cancellation') AS cancellation_tickets
    FROM snapshots sn JOIN tickets t ON t.sub_id = sn.sub_id AND t.opened_at < sn.snapshot_date
    GROUP BY ALL
), pay AS (
    -- a bill is late if it was due 30 days after the bill month and, as of the snapshot, it was either paid
    -- after that or still not paid. A not-yet-due bill says nothing.
    SELECT sn.sub_id, sn.snapshot_date,
           count(*) FILTER (WHERE p.bill_month + INTERVAL 30 DAY < sn.snapshot_date
                              AND (p.paid_at > p.bill_month + INTERVAL 30 DAY OR p.paid_at >= sn.snapshot_date)
                              AND p.bill_month >= sn.snapshot_date - INTERVAL 120 DAY) AS late_bills_3m
    FROM snapshots sn JOIN payments p ON p.sub_id = sn.sub_id AND p.bill_month < sn.snapshot_date
    GROUP BY ALL
), plans AS (
    SELECT sn.sub_id, sn.snapshot_date, count(*) AS downgrades_60d
    FROM snapshots sn JOIN plan_changes pc ON pc.sub_id = sn.sub_id
     AND pc.changed_at < sn.snapshot_date AND pc.changed_at >= sn.snapshot_date - INTERVAL 60 DAY
    GROUP BY ALL
)
SELECT sn.sub_id, sn.snapshot_date,
       datediff('day', s.activated_on, sn.snapshot_date) AS tenure_days, s.plan, s.region,
       coalesce(usage.gb_last_4w, 0) AS gb_last_4w, coalesce(usage.gb_prev_4w, 0) AS gb_prev_4w,
       coalesce(usage.gb_last_4w, 0) / nullif(coalesce(usage.gb_prev_4w, 0), 0) AS usage_ratio,
       coalesce(tix.tickets_30d, 0) AS tickets_30d, coalesce(tix.unresolved_60d, 0) AS unresolved_60d,
       coalesce(tix.cancellation_tickets, 0) AS cancellation_tickets,
       coalesce(pay.late_bills_3m, 0) AS late_bills_3m, coalesce(plans.downgrades_60d, 0) AS downgrades_60d
FROM snapshots sn
JOIN subscribers s USING (sub_id)
LEFT JOIN usage USING (sub_id, snapshot_date) LEFT JOIN tix USING (sub_id, snapshot_date)
LEFT JOIN pay USING (sub_id, snapshot_date) LEFT JOIN plans USING (sub_id, snapshot_date);
