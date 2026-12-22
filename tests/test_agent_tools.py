"""Smoke tests for the Codex/CIRCUL operator layer; no Appium required."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AgentToolSmokeTests(unittest.TestCase):
    def run_main(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "main.py"), *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_default_config_print(self):
        result = self.run_main("--print-config")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("START_DATE=2026-10-10", result.stdout)

    def test_one_off_date_override_does_not_edit_config(self):
        before = (ROOT / "circul" / "config.py").read_text(encoding="utf-8")
        result = self.run_main("--start-date", "2026-11-01", "--end-date", "2026-11-14", "--print-config")
        after = (ROOT / "circul" / "config.py").read_text(encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("START_DATE=2026-11-01", result.stdout)
        self.assertIn("CIRCUL_DATA_2026-11-01_to_2026-11-14.xlsx", result.stdout)
        self.assertEqual(before, after)

    def test_invalid_date_order_is_rejected(self):
        result = self.run_main("--start-date", "2026-11-14", "--end-date", "2026-11-01", "--print-config")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot be after", result.stdout + result.stderr)
