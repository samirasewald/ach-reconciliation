"""Validate inputs, run SQL reconciliation and export control reports."""
import argparse
import csv
import json
import re
import sqlite3
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

from ach_reconcile.generate import FIELDS

SQL = Path(__file__).resolve().parents[1] / "sql"
RESULT_FIELDS = (
    "trace_id", "ledger_count", "bank_count", "ledger_id", "bank_id",
    "ledger_date", "bank_date", "ledger_cents", "bank_cents",
    "variance_cents", "status",
)


def read_records(path: Path):
    seen = set()
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != list(FIELDS):
            raise ValueError(f"{path}: expected columns {', '.join(FIELDS)}")
        for line, row in enumerate(reader, 2):
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("incorrect column count")
                record_id, trace, posted, amount = (row[k].strip() for k in FIELDS)
                if not record_id or not trace:
                    raise ValueError("record_id and trace_id are required")
                if record_id in seen:
                    raise ValueError(f"duplicate record_id {record_id}")
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", posted):
                    raise ValueError("posting_date must be YYYY-MM-DD")
                date.fromisoformat(posted)
                if not re.fullmatch(r"[0-9]{1,10}\.[0-9]{2}", amount):
                    raise ValueError("amount must be positive USD with two decimals")
                whole, fraction = amount.split(".")
                cents = int(whole) * 100 + int(fraction)
                if cents <= 0:
                    raise ValueError("amount must be positive")
                seen.add(record_id)
                yield record_id, trace, posted, cents
            except ValueError as exc:
                raise ValueError(f"{path}:{line}: {exc}") from exc


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(ledger: Path, bank: Path, output: Path, window_days: int = 3):
    if not 0 <= window_days <= 365:
        raise ValueError("window_days must be between 0 and 365")
    # Validate both files before creating any outputs. Build reports in staging.
    inputs = {"ledger": list(read_records(ledger)), "bank": list(read_records(bank))}
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        db = stage / "reconciliation.sqlite"
        with sqlite3.connect(db) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript((SQL / "schema.sql").read_text())
            for table, rows in inputs.items():
                conn.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?)", rows)
            query = (SQL / "reconcile.sql").read_text()
            conn.execute("CREATE TABLE results AS " + query, {"window_days": window_days})
            results = [dict(row) for row in conn.execute("SELECT * FROM results ORDER BY trace_id")]
            details = [dict(row) for row in conn.execute("""
                SELECT r.status, 'ledger' AS source, l.*
                FROM results r JOIN ledger l USING(trace_id) WHERE r.status <> 'MATCHED'
                UNION ALL
                SELECT r.status, 'bank' AS source, b.*
                FROM results r JOIN bank b USING(trace_id) WHERE r.status <> 'MATCHED'
                ORDER BY status, trace_id, source, record_id
            """)]
        conn.close()

        exceptions = [r for r in results if r["status"] != "MATCHED"]
        matched = [r for r in results if r["status"] == "MATCHED"]
        summary = {
            "window_days": window_days,
            "ledger_records": len(inputs["ledger"]),
            "bank_records": len(inputs["bank"]),
            "matched_traces": len(matched),
            "exception_traces": len(exceptions),
            "ledger_match_rate_pct": round(100 * len(matched) / len(inputs["ledger"]), 2)
            if inputs["ledger"] else None,
            "status_counts": dict(sorted(Counter(r["status"] for r in results).items())),
            "matched_cents": sum(r["ledger_cents"] for r in matched),
            "ledger_total_cents": sum(r[3] for r in inputs["ledger"]),
            "bank_total_cents": sum(r[3] for r in inputs["bank"]),
            "net_variance_cents": sum(r["variance_cents"] for r in results),
            "exception_ledger_cents": sum(r["ledger_cents"] for r in exceptions),
            "exception_bank_cents": sum(r["bank_cents"] for r in exceptions),
        }
        for side in ("ledger", "bank"):
            if (sum(r[f"{side}_count"] for r in results) != len(inputs[side])
                or sum(r[f"{side}_cents"] for r in results) != summary[f"{side}_total_cents"]):
                raise RuntimeError(f"{side} control totals failed")
        if summary["net_variance_cents"] != summary["bank_total_cents"] - summary["ledger_total_cents"]:
            raise RuntimeError("variance control failed")
        if len(details) != sum(r["ledger_count"] + r["bank_count"] for r in exceptions):
            raise RuntimeError("exception detail control failed")
        summary["controls_passed"] = True
        write_csv(stage / "reconciliation.csv", RESULT_FIELDS, results)
        write_csv(stage / "exceptions.csv", RESULT_FIELDS, exceptions)
        write_csv(stage / "exception_details.csv",
                  ("status", "source", "record_id", "trace_id", "posting_date", "amount_cents"), details)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        for file in stage.iterdir():
            file.replace(output / file.name)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, default=Path("data/ledger.csv"))
    p.add_argument("--bank", type=Path, default=Path("data/bank.csv"))
    p.add_argument("--output", type=Path, default=Path("output"))
    p.add_argument("--window-days", type=int, default=3)
    args = p.parse_args()
    try:
        print(json.dumps(run(args.ledger, args.bank, args.output, args.window_days), indent=2))
    except (ValueError, OSError, sqlite3.Error) as exc:
        p.exit(1, f"Reconciliation failed: {exc}\n")


if __name__ == "__main__":
    main()
