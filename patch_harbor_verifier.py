#!/usr/bin/env python3
"""Update both Harbor task copies with explicit edge-case semantics and a weighted verifier."""
from pathlib import Path
import re

TASKS = [
    Path("tasks/reconcile-bug-baseline-openrouter"),
    Path("tasks/reconcile-bug"),
]

OLD_RULES = """- Treat `SUCCESS` transactions as valid.
- Treat `FAILED` transactions as failed.
- Exclude `PENDING` transactions from both counts.
- Transaction IDs are case-insensitive; ignore surrounding whitespace.
- For each normalized transaction ID, retain only its latest well-formed row.
- Compare timezone-aware timestamps as UTC instants, not as strings.
- If two valid rows represent the same instant, the later CSV row wins.
- Ignore malformed timestamps and non-finite or invalid amounts before duplicate resolution. A malformed row must never suppress a valid row with the same ID.
- Monetary values must be handled accurately to two decimal places.
- Handle malformed rows deterministically without crashing."""

NEW_RULES = """- Treat `SUCCESS` transactions as valid and include them in `total_valid_amount` and `valid_count`.
- Treat `FAILED` transactions as failed and include them in `failed_count`.
- `PENDING` is a well-formed status and must participate in duplicate resolution; after retaining the latest row, exclude a `PENDING` record from both counts.
- Normalize transaction IDs by trimming surrounding whitespace and applying Unicode case-folding before grouping. IDs such as `Straße` and `STRASSE` therefore refer to the same transaction.
- For each normalized transaction ID, retain only its latest well-formed row, regardless of whether that row has status `SUCCESS`, `FAILED`, or `PENDING`.
- Require ISO-8601 timestamps with an explicit timezone. Compare timestamps as UTC instants, not as strings; ignore malformed or timezone-naive timestamps before duplicate resolution.
- If two well-formed rows represent the same instant, the later CSV row wins.
- Ignore malformed timestamps and non-finite or invalid amounts before duplicate resolution. A malformed row must never suppress a valid row with the same ID.
- Ignore rows with missing IDs or unrecognized statuses before duplicate resolution.
- Monetary values must be handled accurately to two decimal places.
- Handle malformed rows deterministically without crashing."""

VERIFIER = r'''#!/usr/bin/env bash
set -eu
mkdir -p /logs/verifier

python3 - <<'PYTHON'
import csv
import json
import random
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path


def money(low, high, cents):
    return Decimal(random.randint(low, high)) + Decimal(cents)


def run_reconcile(path):
    try:
        proc = subprocess.run(
            ["python3", "/app/reconcile.py", str(path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return None
        result = json.loads(proc.stdout.strip())
        if not isinstance(result, dict):
            return None
        if set(result) != {
            "total_valid_amount", "valid_count", "failed_count"
        }:
            return None
        return result
    except Exception:
        return None


def matches(result, total, valid, failed):
    if result is None:
        return False
    try:
        return (
            Decimal(str(result["total_valid_amount"])) == total
            and result["valid_count"] == valid
            and result["failed_count"] == failed
        )
    except Exception:
        return False


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["tx_id", "timestamp", "amount", "status"])
        writer.writerows(rows)


def check_cli(tmp):
    a = money(10, 99, ".25")
    b = money(100, 299, ".50")
    c = money(5, 45, ".10")
    path = tmp / "cli.csv"
    write_csv(path, [
        ["cli-a", "2026-01-10T10:00:00Z", str(a), "SUCCESS"],
        ["cli-b", "2026-01-10T11:00:00Z", str(b), "SUCCESS"],
        ["cli-c", "2026-01-10T12:00:00Z", str(c), "FAILED"],
    ])
    return matches(run_reconcile(path), a + b, 2, 1)


def check_logic(tmp):
    successes = [money(20, 150, ".33") for _ in range(3)]
    pending = money(50, 200, ".75")
    failed = [money(10, 80, ".15") for _ in range(2)]
    path = tmp / "logic.csv"
    rows = []
    for i, value in enumerate(successes):
        rows.append([
            f"success-{i}", f"2026-02-01T0{i}:00:00Z",
            str(value), "SUCCESS"
        ])
    rows.append(["pending", "2026-02-01T04:00:00Z", str(pending), "PENDING"])
    for i, value in enumerate(failed):
        rows.append([
            f"failed-{i}", f"2026-02-01T0{5+i}:00:00Z",
            str(value), "FAILED"
        ])
    rows.extend([
        ["bad-amount", "2026-02-01T08:00:00Z", "not-a-number", "SUCCESS"],
        ["nonfinite", "2026-02-01T09:00:00Z", "NaN", "SUCCESS"],
    ])
    write_csv(path, rows)
    return matches(run_reconcile(path), sum(successes), 3, 2)


def check_timezone_order(tmp):
    earlier = money(100, 300, ".40")
    later = money(400, 700, ".85")
    path = tmp / "timezone.csv"
    write_csv(path, [
        # 12:00 +05:30 is 06:30Z; 10:00Z is later despite lexical order.
        [" TX_ZONE ", "2026-03-01T12:00:00+05:30", str(earlier), "FAILED"],
        ["tx_zone", "2026-03-01T10:00:00Z", str(later), "SUCCESS"],
    ])
    return matches(run_reconcile(path), later, 1, 0)


def check_equal_instant_tie(tmp):
    loser = money(20, 80, ".22")
    winner = money(100, 200, ".34")
    path = tmp / "tie.csv"
    write_csv(path, [
        [" Tx_Tie ", "2026-03-02T12:00:00+02:00", str(loser), "FAILED"],
        ["tx_tie", "2026-03-02T10:00:00Z", str(winner), "SUCCESS"],
    ])
    return matches(run_reconcile(path), winner, 1, 0)


def check_malformed_rows(tmp):
    old_valid = money(10, 40, ".11")
    middle_valid = money(50, 120, ".44")
    path = tmp / "malformed.csv"
    write_csv(path, [
        [" Tx_Keep ", "2026-03-03T09:00:00Z", str(old_valid), "SUCCESS"],
        # This newer row is malformed and must not suppress the valid row.
        ["tx_keep", "2026-03-03T12:00:00Z", "not-a-number", "SUCCESS"],
        ["TX_KEEP", "2026-03-03T10:00:00Z", str(middle_valid), "SUCCESS"],
    ])
    return matches(run_reconcile(path), middle_valid, 1, 0)


def check_unicode_casefold(tmp):
    earlier = money(40, 90, ".13")
    later = money(100, 180, ".27")
    path = tmp / "unicode.csv"
    write_csv(path, [
        ["Straße", "2026-04-01T09:00:00Z", str(earlier), "SUCCESS"],
        ["STRASSE", "2026-04-01T10:00:00Z", str(later), "FAILED"],
    ])
    # Unicode case-folding merges these IDs; only the later FAILED row remains.
    return matches(run_reconcile(path), Decimal("0.00"), 0, 1)


def check_pending_supersedes_success(tmp):
    earlier = money(100, 250, ".50")
    pending = money(300, 500, ".75")
    path = tmp / "pending_latest.csv"
    write_csv(path, [
        ["tx-pending", "2026-05-01T09:00:00Z", str(earlier), "SUCCESS"],
        ["TX-PENDING", "2026-05-01T10:00:00Z", str(pending), "PENDING"],
    ])
    # The latest PENDING record wins duplicate resolution, then contributes
    # to neither the valid total/count nor failed_count.
    return matches(run_reconcile(path), Decimal("0.00"), 0, 0)


checks = [
    ("cli", 0.20, check_cli),
    ("logic", 0.30, check_logic),
    ("timezone_order", 0.15, check_timezone_order),
    ("equal_instant_tie", 0.10, check_equal_instant_tie),
    ("malformed_rows", 0.10, check_malformed_rows),
    ("unicode_casefold", 0.10, check_unicode_casefold),
    ("pending_latest", 0.05, check_pending_supersedes_success),
]

with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    results = []
    for name, weight, check in checks:
        try:
            passed = bool(check(tmp))
        except Exception:
            passed = False
        results.append((name, weight, passed))

score = round(sum(weight for _, weight, passed in results if passed) + 1e-9, 2)
Path("/logs/verifier/reward.txt").write_text(f"{score:.2f}\n")
print(" | ".join(
    f"{name}={'PASS' if passed else 'FAIL'} ({weight:.2f})"
    for name, weight, passed in results
))
print(f"Weighted reward={score:.2f}")
PYTHON
'''

for task in TASKS:
    if not task.is_dir():
        raise SystemExit(f"Missing task directory: {task}")
    instruction = task / "instruction.md"
    old = instruction.read_text(encoding="utf-8")
    rule_pattern = re.compile(
        r"- Treat `SUCCESS` transactions as valid\.\s*"
        r"- Treat `FAILED` transactions as failed\.\s*"
        r"- Exclude `PENDING` transactions from both counts\.\s*"
        r"- Transaction IDs are case-insensitive; ignore surrounding whitespace\.\s*"
        r"- For each normalized transaction ID, retain only its latest well-formed row\.\s*"
        r"- Compare timezone-aware timestamps as UTC instants, not as strings\.\s*"
        r"- If two valid rows represent the same instant, the later CSV row wins\.\s*"
        r"- Ignore malformed timestamps and non-finite or invalid amounts before duplicate resolution\. A malformed row must never suppress a valid row with the same ID\.\s*"
        r"- Monetary values must be handled accurately to two decimal places\.\s*"
        r"- Handle malformed rows deterministically without crashing\.",
        re.MULTILINE,
    )
    if NEW_RULES in old:
        updated = old
    else:
        updated, count = rule_pattern.subn(NEW_RULES, old, count=1)
        if count != 1:
            raise SystemExit(
                f"Expected behavior section not found in {instruction}; no changes made to this file"
            )
    instruction.write_text(updated, encoding="utf-8")
    test_file = task / "tests" / "test.sh"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text(VERIFIER, encoding="utf-8")
    test_file.chmod(0o755)
    print(f"Updated {task}")

print("Done. Both task copies now use the same clarified rules and weighted verifier.")
print("Weights: CLI 0.20 + logic 0.30 + Bug 3 edge checks 0.50 = 1.00.")
