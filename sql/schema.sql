CREATE TABLE ledger (
    record_id TEXT PRIMARY KEY NOT NULL,
    trace_id TEXT NOT NULL,
    posting_date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0)
);
CREATE TABLE bank (
    record_id TEXT PRIMARY KEY NOT NULL,
    trace_id TEXT NOT NULL,
    posting_date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0)
);
CREATE INDEX ledger_trace ON ledger(trace_id);
CREATE INDEX bank_trace ON bank(trace_id);
