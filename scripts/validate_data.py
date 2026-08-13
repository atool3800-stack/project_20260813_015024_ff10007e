#!/usr/bin/env python3
"""
validate_data.py
================
Lightweight schema/data-quality validator for the annual AU/NZ
project-status source dataset. Used by the CI workflow to fail fast
when the CSV is malformed or missing required fields.

Usage
-----
    python scripts/validate_data.py data/projects_2025-26.csv
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REQUIRED_FIELDS = [
    "project_id", "project_name", "region", "sector", "priority", "status",
    "owner", "budget_range", "key_milestone", "risk_level", "progress_pct",
    "fiscal_year", "last_updated",
]

VALID_REGIONS = {"CTH", "ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "NZ"}
VALID_PRIORITIES = {"P1", "P2", "P3", "P4"}
VALID_STATUSES = {
    "Completed", "On Track", "In Progress", "At Risk",
    "Delayed", "On Hold", "Not Started", "Cancelled",
}
VALID_RISKS = {"Low", "Medium", "High", "Critical"}


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python scripts/validate_data.py <csv_path>")
        return 2
    csv_path = Path(sys.argv[1])
    if not csv_path.exists():
        print(f"error: data file not found: {csv_path}")
        return 1

    errors = []
    rows = 0
    seen_ids = set()
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_FIELDS if c not in reader.fieldnames]
        if missing:
            errors.append(f"missing required column(s): {', '.join(missing)}")
        for row in reader:
            rows += 1
            pid = (row.get("project_id") or "").strip()
            if not pid:
                errors.append(f"row {rows}: empty project_id")
            elif pid in seen_ids:
                errors.append(f"row {rows}: duplicate project_id {pid!r}")
            seen_ids.add(pid)
            if (row.get("region") or "").strip() not in VALID_REGIONS:
                errors.append(f"row {rows} ({pid}): invalid region {row.get('region')!r}")
            if (row.get("priority") or "").strip() not in VALID_PRIORITIES:
                errors.append(f"row {rows} ({pid}): invalid priority {row.get('priority')!r}")
            if (row.get("status") or "").strip() not in VALID_STATUSES:
                errors.append(f"row {rows} ({pid}): invalid status {row.get('status')!r}")
            if (row.get("risk_level") or "").strip() not in VALID_RISKS:
                errors.append(f"row {rows} ({pid}): invalid risk_level {row.get('risk_level')!r}")
            progress = (row.get("progress_pct") or "").strip()
            if progress and not progress.replace(".", "", 1).isdigit():
                errors.append(f"row {rows} ({pid}): non-numeric progress_pct {progress!r}")

    if errors:
        print(f"validation FAILED: {len(errors)} error(s) across {rows:,} rows")
        for e in errors[:50]:
            print(f"  - {e}")
        return 1

    print(f"validation OK: {rows:,} rows, all required columns and value domains valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
