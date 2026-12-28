-- Run against the generated reconciliation.sqlite database.
-- Exception aging/amount investigations: all original rows, not just trace totals.
SELECT r.status, 'ledger' AS source, l.*
FROM results r JOIN ledger l USING(trace_id)
WHERE r.status <> 'MATCHED'
UNION ALL
SELECT r.status, 'bank' AS source, b.*
FROM results r JOIN bank b USING(trace_id)
WHERE r.status <> 'MATCHED'
ORDER BY status, trace_id, source, record_id;

-- Operational exception queue by type and exposure.
SELECT status, COUNT(*) AS traces, SUM(ledger_count) AS ledger_records,
       SUM(bank_count) AS bank_records, SUM(ledger_cents) AS ledger_cents,
       SUM(bank_cents) AS bank_cents, SUM(variance_cents) AS net_variance_cents
FROM results GROUP BY status ORDER BY status;

-- Balance check: differences must equal zero.
SELECT
    (SELECT COALESCE(SUM(amount_cents), 0) FROM ledger) -
    COALESCE(SUM(ledger_cents), 0) AS ledger_control_difference,
    (SELECT COALESCE(SUM(amount_cents), 0) FROM bank) -
    COALESCE(SUM(bank_cents), 0) AS bank_control_difference
FROM results;
