-- The shortcut: compute each subscriber's features once, from everything in the tables, and attach them to
-- every snapshot. Looks harmless in a notebook; it lets the future into the past.
CREATE OR REPLACE TABLE features_naive AS
WITH per_sub AS (
    SELECT s.sub_id, s.activated_on, s.plan, s.region,
           (SELECT sum(data_gb) FROM usage_weekly u WHERE u.sub_id = s.sub_id
              AND u.week_start >= (SELECT max(week_start) FROM usage_weekly w WHERE w.sub_id = s.sub_id) - INTERVAL 21 DAY)
               AS gb_last_4w,
           (SELECT sum(data_gb) FROM usage_weekly u WHERE u.sub_id = s.sub_id
              AND u.week_start <  (SELECT max(week_start) FROM usage_weekly w WHERE w.sub_id = s.sub_id) - INTERVAL 21 DAY
              AND u.week_start >= (SELECT max(week_start) FROM usage_weekly w WHERE w.sub_id = s.sub_id) - INTERVAL 49 DAY)
               AS gb_prev_4w,
           (SELECT count(*) FROM tickets t WHERE t.sub_id = s.sub_id AND t.category <> 'cancellation') AS tickets_30d,
           (SELECT count(*) FROM tickets t WHERE t.sub_id = s.sub_id AND NOT t.resolved) AS unresolved_60d,
           (SELECT count(*) FROM tickets t WHERE t.sub_id = s.sub_id AND t.category = 'cancellation') AS cancellation_tickets,
           (SELECT count(*) FROM payments p WHERE p.sub_id = s.sub_id AND p.paid_at > p.bill_month + INTERVAL 30 DAY)
               AS late_bills_3m,
           (SELECT count(*) FROM plan_changes pc WHERE pc.sub_id = s.sub_id) AS downgrades_60d
    FROM subscribers s
)
SELECT sn.sub_id, sn.snapshot_date, datediff('day', p.activated_on, sn.snapshot_date) AS tenure_days, p.plan, p.region,
       coalesce(p.gb_last_4w, 0) AS gb_last_4w, coalesce(p.gb_prev_4w, 0) AS gb_prev_4w,
       coalesce(p.gb_last_4w, 0) / nullif(coalesce(p.gb_prev_4w, 0), 0) AS usage_ratio,
       p.tickets_30d, p.unresolved_60d, p.cancellation_tickets, p.late_bills_3m, p.downgrades_60d
FROM snapshots sn JOIN per_sub p USING (sub_id);
