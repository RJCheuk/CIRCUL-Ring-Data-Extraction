#!/usr/bin/env python3
"""Run preflight, extraction, and workbook validation as one Agent operation."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPTS = Path(__file__).resolve().parent
LOG_DIR = ROOT / "run_logs"
PYTHON = ROOT / ".venv" / "bin" / "python"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)


def _alive() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:4723/status", timeout=2) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--no-start-appium", action="store_true")
    args = parser.parse_args()
    preflight = subprocess.run(
        [str(PYTHON), str(SCRIPTS / "preflight_check.py"), "--allow-appium-stopped"],
        cwd=ROOT, check=False,
    )
    if preflight.returncode:
        return preflight.returncode

    LOG_DIR.mkdir(exist_ok=True)
    log_path = LOG_DIR / f"circul_{args.start_date}_to_{args.end_date}.log"
    appium = None
    handle = None
    try:
        if not _alive():
            if args.no_start_appium:
                print("Appium is not running and --no-start-appium was supplied.")
                return 1
            handle = (LOG_DIR / "appium_agent.log").open("a", encoding="utf-8")
            appium = subprocess.Popen(["appium"], cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT)
            for _ in range(30):
                if _alive():
                    break
                if appium.poll() is not None:
                    break
                time.sleep(0.5)
            if not _alive():
                print(f"Appium did not become ready. See {LOG_DIR / 'appium_agent.log'}")
                return 1

        command = [str(PYTHON), str(ROOT / "main.py"), "--start-date", args.start_date, "--end-date", args.end_date]
        print("CIRCUL Extraction Agent — executing plan")
        print("Command:", " ".join(command))
        with log_path.open("w", encoding="utf-8") as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
        print(f"Run log: {log_path}")
        if result.returncode:
            print(f"Extraction exited with status {result.returncode}")
            return result.returncode
        return subprocess.run(
            [str(PYTHON), str(SCRIPTS / "validate_output.py"), "--start-date", args.start_date, "--end-date", args.end_date],
            cwd=ROOT, check=False,
        ).returncode
    finally:
        if appium is not None and appium.poll() is None:
            appium.terminate()
            try:
                appium.wait(timeout=5)
            except subprocess.TimeoutExpired:
                appium.kill()
        if handle is not None:
            handle.close()


if __name__ == "__main__":
    raise SystemExit(main())
