-- The shortcut: one row per customer, "did they churn this year?", with features computed up to each
-- customer's last activity. For a leaver that means the weeks right before they left, including the
-- cancellation call. Nothing here is dated relative to a prediction moment.
CREATE OR REPLACE TABLE features_naive AS
WITH last_seen AS (
    SELECT s.sub_id, s.activated_on, s.plan, s.region,
           coalesce(c.churned_at, TIMESTAMP '2024-12-31') AS as_of, c.churned_at IS NOT NULL AS churned_in_2024
    FROM subscribers s LEFT JOIN churn_events c USING (sub_id)
)
SELECT ls.sub_id, ls.as_of, ls.churned_in_2024,
       datediff('day', ls.activated_on, ls.as_of) AS tenure_days, ls.plan, ls.region,
       coalesce(sum(u.data_gb) FILTER (WHERE u.week_start >= ls.as_of - INTERVAL 28 DAY), 0) AS gb_last_4w,
       coalesce(sum(u.data_gb) FILTER (WHERE u.week_start < ls.as_of - INTERVAL 28 DAY
                                         AND u.week_start >= ls.as_of - INTERVAL 56 DAY), 0) AS gb_prev_4w,
       coalesce(sum(u.data_gb) FILTER (WHERE u.week_start >= ls.as_of - INTERVAL 28 DAY), 0)
         / nullif(coalesce(sum(u.data_gb) FILTER (WHERE u.week_start < ls.as_of - INTERVAL 28 DAY
                                                    AND u.week_start >= ls.as_of - INTERVAL 56 DAY), 0), 0) AS usage_ratio,
       (SELECT count(*) FROM tickets t WHERE t.sub_id = ls.sub_id AND t.category <> 'cancellation'
          AND t.opened_at >= ls.as_of - INTERVAL 30 DAY) AS tickets_30d,
       (SELECT count(*) FROM tickets t WHERE t.sub_id = ls.sub_id AND NOT t.resolved
          AND t.opened_at >= ls.as_of - INTERVAL 60 DAY) AS unresolved_60d,
       (SELECT count(*) FROM tickets t WHERE t.sub_id = ls.sub_id AND t.category = 'cancellation') AS cancellation_tickets,
       (SELECT count(*) FROM payments p WHERE p.sub_id = ls.sub_id AND p.paid_at > p.bill_month + INTERVAL 30 DAY
          AND p.bill_month >= ls.as_of - INTERVAL 120 DAY) AS late_bills_3m,
       (SELECT count(*) FROM plan_changes pc WHERE pc.sub_id = ls.sub_id
          AND pc.changed_at >= ls.as_of - INTERVAL 60 DAY) AS downgrades_60d
FROM last_seen ls LEFT JOIN usage_weekly u ON u.sub_id = ls.sub_id
GROUP BY ls.sub_id, ls.as_of, ls.churned_in_2024, ls.activated_on, ls.plan, ls.region;
