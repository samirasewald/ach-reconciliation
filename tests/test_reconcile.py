import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ach_reconcile.generate import FIELDS, generate
from ach_reconcile.reconcile import read_records, run


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / "ledger.csv"
        self.bank = self.root / "bank.csv"
        self.out = self.root / "out"

    def write(self, path, rows):
        with path.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(FIELDS)
            writer.writerows(rows)

    def case(self, ledger_rows, bank_rows, window=3):
        self.write(self.ledger, ledger_rows)
        self.write(self.bank, bank_rows)
        return run(self.ledger, self.bank, self.out, window)

    def row(self, id="L1", trace="T1", day="2026-01-01", amount="100.00"):
        return id, trace, day, amount

    def test_exact_match(self):
        s = self.case([self.row()], [self.row("B1", day="2026-01-04")])
        self.assertEqual(s["matched_traces"], 1)
        self.assertEqual(s["matched_cents"], 10000)

    def test_amount_mismatch_cent_precision(self):
        s = self.case([self.row(amount="0.10")], [self.row("B1", amount="0.11")])
        self.assertEqual(s["status_counts"], {"AMOUNT_MISMATCH": 1})
        self.assertEqual(s["net_variance_cents"], 1)

    def test_late_date(self):
        s = self.case([self.row()], [self.row("B1", day="2026-01-05")])
        self.assertEqual(s["status_counts"], {"DATE_MISMATCH": 1})

    def test_early_date(self):
        s = self.case([self.row(day="2026-01-02")], [self.row("B1")])
        self.assertEqual(s["status_counts"], {"DATE_MISMATCH": 1})

    def test_configurable_window(self):
        s = self.case([self.row()], [self.row("B1", day="2026-01-04")], 2)
        self.assertEqual(s["status_counts"], {"DATE_MISMATCH": 1})

    def test_unmatched_both_sides(self):
        s = self.case([self.row()], [self.row("B1", trace="T2")])
        self.assertEqual(s["status_counts"], {"BANK_ONLY": 1, "LEDGER_ONLY": 1})
        self.assertEqual(s["net_variance_cents"], 0)
        self.assertEqual(s["exception_traces"], 2)

    def test_duplicates_do_not_fan_out(self):
        s = self.case([self.row(), self.row("L2")],
                      [self.row("B1"), self.row("B2"), self.row("B3")])
        self.assertEqual(s["status_counts"], {"DUPLICATE_TRACE": 1})
        self.assertEqual(s["ledger_total_cents"], 20000)
        self.assertEqual(s["bank_total_cents"], 30000)
        with (self.out / "exception_details.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 5)

    def test_duplicate_trace_even_with_no_settlement(self):
        s = self.case([self.row(), self.row("L2")], [])
        self.assertEqual(s["status_counts"], {"DUPLICATE_TRACE": 1})

    def test_empty_inputs(self):
        s = self.case([], [])
        self.assertIsNone(s["ledger_match_rate_pct"])
        self.assertTrue(s["controls_passed"])
        self.assertEqual(s["net_variance_cents"], 0)

    def test_duplicate_record_id_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate record_id"):
            self.case([self.row(), self.row(trace="T2")], [])
        self.assertFalse(self.out.exists())

    def test_invalid_input(self):
        for change in ({"amount": "1.001"}, {"amount": "-1.00"}, {"amount": "0.00"},
                       {"day": "2026-02-30"}, {"trace": ""}):
            with self.subTest(change=change):
                self.write(self.ledger, [self.row(**change)])
                with self.assertRaises(ValueError):
                    list(read_records(self.ledger))

    def test_invalid_header(self):
        self.ledger.write_text("bad,header\n")
        with self.assertRaisesRegex(ValueError, "expected columns"):
            list(read_records(self.ledger))

    def test_invalid_window(self):
        with self.assertRaises(ValueError):
            self.case([], [], -1)

    def test_seeded_dataset_and_sql_controls(self):
        generate(self.root)
        s = run(self.ledger, self.bank, self.out)
        self.assertEqual((s["ledger_records"], s["bank_records"]), (1000, 1005))
        self.assertEqual(s["status_counts"], {
            "MATCHED": 940, "AMOUNT_MISMATCH": 20, "BANK_ONLY": 15,
            "DATE_MISMATCH": 10, "DUPLICATE_TRACE": 10, "LEDGER_ONLY": 20})
        self.assertEqual(s["ledger_match_rate_pct"], 94.0)
        self.assertTrue(s["controls_passed"])
        self.assertEqual(json.loads((self.out / "summary.json").read_text()), s)
        with sqlite3.connect(self.out / "reconciliation.sqlite") as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM results").fetchone()[0], 1015)
            self.assertEqual(conn.execute("SELECT SUM(variance_cents) FROM results").fetchone()[0],
                             s["bank_total_cents"] - s["ledger_total_cents"])
        # Rerun without retaining or duplicating old rows.
        self.assertEqual(run(self.ledger, self.bank, self.out), s)


if __name__ == "__main__":
    unittest.main()
