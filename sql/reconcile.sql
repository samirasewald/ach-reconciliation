-- One row per trace; aggregate before joining to prevent duplicate fanout.
-- Only unambiguous exact-dollar matches within the date window are accepted.
WITH l AS (
    SELECT trace_id, COUNT(*) AS n, SUM(amount_cents) AS cents,
           MIN(posting_date) AS first_date, MIN(record_id) AS first_id
    FROM ledger GROUP BY trace_id
), b AS (
    SELECT trace_id, COUNT(*) AS n, SUM(amount_cents) AS cents,
           MIN(posting_date) AS first_date, MIN(record_id) AS first_id
    FROM bank GROUP BY trace_id
), traces AS (
    SELECT trace_id FROM l UNION SELECT trace_id FROM b
)
SELECT t.trace_id,
       COALESCE(l.n, 0) AS ledger_count,
       COALESCE(b.n, 0) AS bank_count,
       CASE WHEN l.n = 1 THEN l.first_id END AS ledger_id,
       CASE WHEN b.n = 1 THEN b.first_id END AS bank_id,
       CASE WHEN l.n = 1 THEN l.first_date END AS ledger_date,
       CASE WHEN b.n = 1 THEN b.first_date END AS bank_date,
       COALESCE(l.cents, 0) AS ledger_cents,
       COALESCE(b.cents, 0) AS bank_cents,
       COALESCE(b.cents, 0) - COALESCE(l.cents, 0) AS variance_cents,
       CASE
           WHEN l.n > 1 OR b.n > 1 THEN 'DUPLICATE_TRACE'
           WHEN l.n IS NULL THEN 'BANK_ONLY'
           WHEN b.n IS NULL THEN 'LEDGER_ONLY'
           WHEN l.cents <> b.cents THEN 'AMOUNT_MISMATCH'
           WHEN julianday(b.first_date) - julianday(l.first_date)
                NOT BETWEEN 0 AND :window_days THEN 'DATE_MISMATCH'
           ELSE 'MATCHED'
       END AS status
FROM traces t
LEFT JOIN l USING (trace_id)
LEFT JOIN b USING (trace_id)
ORDER BY t.trace_id;
