#!/usr/bin/env python3
"""Validate the structure and date coverage of a generated workbook."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[4]
REQUIRED_SHEETS = {"Original", "Converted", "insight_all", "Data Verification"}


def _dates(start: date, end: date) -> list[str]:
    result = []
    current = start
    while current <= end:
        result.append(current.isoformat())
        current += timedelta(days=1)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbook", type=Path)
    parser.add_argument("--start-date", type=date.fromisoformat)
    parser.add_argument("--end-date", type=date.fromisoformat)
    args = parser.parse_args()
    workbook = args.workbook
    if workbook is None and args.start_date and args.end_date:
        workbook = ROOT / f"CIRCUL_DATA_{args.start_date}_to_{args.end_date}.xlsx"
    if workbook is None:
        candidates = sorted(ROOT.glob("CIRCUL_DATA_*.xlsx"), key=lambda item: item.stat().st_mtime, reverse=True)
        workbook = candidates[0] if candidates else None
    failures: list[str] = []
    if workbook is None or not workbook.exists():
        failures.append(f"Workbook not found: {workbook}")
    else:
        try:
            wb = load_workbook(workbook, read_only=True, data_only=False)
            missing = REQUIRED_SHEETS - set(wb.sheetnames)
            if missing:
                failures.append("Missing required sheets: " + ", ".join(sorted(missing)))
            expected = _dates(args.start_date, args.end_date) if args.start_date and args.end_date else []
            if expected and "insight_all" in wb.sheetnames:
                values = {str(cell.value).strip() for row in wb["insight_all"].iter_rows() for cell in row
                          if cell.value is not None}
                for item in expected:
                    if item not in values:
                        failures.append(f"Metrics snapshot missing date {item}")
        except Exception as exc:
            failures.append(f"Workbook cannot be opened: {exc}")
    print("CIRCUL Extraction Agent — output validation")
    print("=" * 72)
    print(f"Workbook: {workbook}")
    for failure in failures:
        print("FAIL ", failure)
    if not failures:
        print("PASS  Required workbook structure and requested dates are present")
    print("=" * 72)
    print("VALID" if not failures else "INVALID")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
