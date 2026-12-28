# ACH Transaction Reconciliation System

A Python and SQL portfolio project for payment operations, financial controls, and exception management. It compares an internal ACH deposit ledger against a simulated bank settlement feed, identifies discrepancies, and produces an auditable reconciliation report.

**All data is synthetic.** No banking credentials, real customer information, or employer data is used. This is a demonstration of reconciliation logic, not a production payment processor or an implementation of the NACHA file format.

## Demo results

Seed 42; 3-calendar-day settlement window. Results reproduced from the included CSV files.

| Metric | Value |
|---|---:|
| Internal ledger records | 1,000 |
| Bank settlement records | 1,005 |
| Automatically matched deposits | 940 |
| Ledger record match rate | 94.0% |
| Matched deposit value | $960,989.53 |
| Exceptions (unique trace groups) | 75 |
| Ledger total | $1,023,912.84 |
| Bank total | $1,029,583.74 |
| Net bank-minus-ledger variance | $5,670.90 |
| Control checks | Passed |

The net variance is not the value of all exceptions: offsetting variances can cancel. The exception queue preserves each trace and every underlying source row, including duplicate records.

| Exception | Trace groups | Suggested investigation |
|---|---:|---|
| Amount mismatch | 20 | Compare expected deposit and settlement amounts |
| Ledger only | 20 | Investigate unsettled or missing deposits |
| Bank only | 15 | Investigate unidentified settlements |
| Date mismatch | 10 | Review processing delays and posting dates |
| Duplicate trace | 10 | Review duplicate or conflicting entries before matching |

## Architecture

```text
Synthetic ledger.csv -----+
                          +--> Python validation --> SQLite staging
Synthetic bank.csv -------+                              |
                                                   SQL matching
                                                         |
                                       +-----------------+----------------+
                                       |                 |                |
                                  Matched rows     Exception queue    Control totals
                                       |                 |                |
                                       +---------- CSV / JSON / SQLite --+
```

## Getting started

Requirements: Python 3.10+; no third-party packages, API keys, or database server.

From the repository root:

```bash
python -m ach_reconcile.generate
python -m ach_reconcile.reconcile
python -m unittest discover -s tests -v
```

The sample inputs are already included; generating them again is optional (default seed 42). You can also supply a new input pair:

```bash
python -m ach_reconcile.reconcile --ledger data/ledger.csv --bank data/bank.csv --window-days 3 --output output
```

## Matching policy

1. Load each positive USD deposit amount as integer cents (never a floating-point amount). Validate headers, dates, IDs, and amounts. Reject duplicate record IDs within one file.
2. Aggregate records by fictional trace ID before comparing sources. A trace appearing multiple times on either side becomes a duplicate exception; never auto-match it.
3. For unique traces, require a record on both sides, exact amounts, and a bank posting date between the ledger date and the configured window (inclusive). Default: three calendar days.
4. Record one primary status per trace using precedence: duplicate → bank only → ledger only → amount mismatch → date mismatch → matched.
5. Independently check record counts and cent totals against both input files, confirm bank-minus-ledger variance, and verify that all exception source records are retained. A failed control aborts output publication.

A zero net variance is not proof of successful reconciliation. The same amount on a different trace is not automatically matched.

## Input data dictionary

| Field | Type | Meaning |
|---|---|---|
| record_id | text | Unique identifier within a source |
| trace_id | text | Fictional shared reconciliation key |
| posting_date | ISO date | YYYY-MM-DD |
| amount | decimal text | Positive USD amount, exactly two decimal places |

## Reports

Generated in `output/`:

- `reconciliation.csv`: one row per trace, including both source counts, amount totals, IDs and dates for unique records, variance and status.
- `exceptions.csv`: nonmatched traces for operational review.
- `exception_details.csv`: every original source record associated with an exception.
- `summary.json`: counts, ledger match rate, exception totals, total variance and control status.
- `reconciliation.sqlite`: source tables and the reconciliation results for ad hoc analysis.

All fields ending in `_cents` use integer USD cents. A positive variance means the bank total exceeds the ledger total. The ledger match rate denominator is all ledger records; duplicate groups cannot increase the numerator.

Inspect the database with SQLite or any SQL client. Example queries are in [sql/analysis.sql](sql/analysis.sql).

```sql
SELECT status, COUNT(*) AS traces,
       SUM(variance_cents) AS net_variance_cents
FROM results
GROUP BY status
ORDER BY status;
```

## Repository layout

```text
ach_reconcile/   Python input validation, generation and reporting
data/            Reproducible synthetic input datasets
sql/             Table schema, matching logic and analysis queries
tests/           Unit and integration tests
examples/        Sample summary and exception queue
.github/         Continuous integration configuration
```

See [sample summary](examples/summary.json) and [sample exception queue](examples/exceptions.csv).

## Scope and limitations

This model handles one-to-one, incoming positive USD deposits only. It uses a fictional trace, not real ACH trace semantics. No debits, returns, reversals, fees, partial settlements, batched matching, holiday calendars or live bank integrations are implemented. Duplicate traces are held rather than guessed; exception resolution is manual. The posting date window is calendar days, not banking days. Outputs are staged before replacement, but the individual file replacements are not a single atomic transaction. For production, add access controls, immutable run IDs, source file hashes, secure retention, bank-specific holiday logic, operational approval workflows and recovery procedures.

## Portfolio relevance

This project demonstrates SQL joins and aggregation, Python data validation, financial control totals, exception classification, reproducibility, and automated testing. It is intended as an educational implementation for fintech payments operations and analytics.
