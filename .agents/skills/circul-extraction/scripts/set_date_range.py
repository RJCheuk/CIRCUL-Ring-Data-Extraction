#!/usr/bin/env python3
"""Validate a date range and optionally persist the defaults."""

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CONFIG = ROOT / "circul" / "config.py"


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid date {value!r}; use YYYY-MM-DD") from exc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("start_date", type=_date)
    parser.add_argument("end_date", type=_date)
    parser.add_argument("--persist", action="store_true")
    args = parser.parse_args()
    if args.start_date > args.end_date:
        parser.error("start_date cannot be after end_date")
    if args.persist:
        text = CONFIG.read_text(encoding="utf-8")
        for name, value in (("DEFAULT_START_DATE", args.start_date), ("DEFAULT_END_DATE", args.end_date)):
            pattern = rf"^{name}\s*=\s*date\([^\n]+\)$"
            text, count = re.subn(pattern, f"{name} = date({value.year}, {value.month}, {value.day})", text, flags=re.MULTILINE)
            if count != 1:
                raise SystemExit(f"Expected one {name} assignment")
        CONFIG.write_text(text, encoding="utf-8")
        print(f"Persisted defaults in {CONFIG}")
    else:
        print("Config not modified")
    print(f"One-off command: python main.py --start-date {args.start_date} --end-date {args.end_date}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
