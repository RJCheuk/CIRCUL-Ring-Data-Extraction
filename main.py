"""Run the CIRCUL extraction workflow with Agent-friendly runtime options."""

from __future__ import annotations

import argparse
import os
from datetime import date


def _iso_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}; expected YYYY-MM-DD."
        ) from exc


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run CIRCUL Android extraction.")
    parser.add_argument("--start-date", type=_iso_date)
    parser.add_argument("--end-date", type=_iso_date)
    parser.add_argument("--output-file")
    parser.add_argument("--print-config", action="store_true")
    return parser.parse_args()


def _apply_overrides(args: argparse.Namespace) -> None:
    if bool(args.start_date) != bool(args.end_date):
        raise SystemExit("--start-date and --end-date must be provided together.")
    if args.start_date and args.end_date:
        start = date.fromisoformat(args.start_date)
        end = date.fromisoformat(args.end_date)
        if start > end:
            raise SystemExit("--start-date cannot be after --end-date.")
        os.environ["CIRCUL_START_DATE"] = args.start_date
        os.environ["CIRCUL_END_DATE"] = args.end_date
    if args.output_file:
        os.environ["CIRCUL_OUTPUT_FILE"] = args.output_file


def _load_runtime_config():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent / "circul" / "config.py"
    spec = importlib.util.spec_from_file_location("circul_runtime_config", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"Could not load runtime config: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    args = _parse_args()
    _apply_overrides(args)
    config = _load_runtime_config()
    if args.print_config:
        print(f"START_DATE={config.START_DATE.isoformat()}")
        print(f"END_DATE={config.END_DATE.isoformat()}")
        print(f"OUTPUT_FILE={config.OUTPUT_FILE}")
        return

    from circul.orchestrator import main as run_orchestrator

    run_orchestrator()


if __name__ == "__main__":
    main()
