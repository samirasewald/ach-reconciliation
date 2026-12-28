"""Generate reproducible, entirely fictional USD deposit records."""
import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

FIELDS = ("record_id", "trace_id", "posting_date", "amount")


def generate(directory: Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    directory.mkdir(parents=True, exist_ok=True)
    ledger, bank = [], []
    start = date(2026, 1, 5)

    def record(prefix, index, trace, day, cents):
        return dict(record_id=f"{prefix}-{index:05d}", trace_id=trace,
                    posting_date=day.isoformat(),
                    amount=f"{cents // 100}.{cents % 100:02d}")

    for i in range(1000):
        trace = f"SIM-{i:06d}"
        day = start + timedelta(days=i % 20)
        cents = rng.randint(500, 200_000)
        ledger.append(record("L", i, trace, day, cents))
        if i >= 980:
            continue  # missing settlement
        if 940 <= i < 960:
            cents += 125  # amount mismatch
        lag = 7 if 960 <= i < 970 else rng.randint(0, 2)
        bank.append(record("B", i, trace, day + timedelta(days=lag), cents))
        if 970 <= i < 980:
            bank.append(record("D", i, trace, day + timedelta(days=lag), cents))
    for i in range(15):
        bank.append(record("O", i, f"ORPHAN-{i:03d}", start, rng.randint(500, 200_000)))
    rng.shuffle(bank)
    for filename, rows in (("ledger.csv", ledger), ("bank.csv", bank)):
        with (directory / filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate(args.output, args.seed)
