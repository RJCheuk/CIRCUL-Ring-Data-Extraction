#!/usr/bin/env python3
"""Check the local environment before a CIRCUL extraction run."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def _run(command: list[str]) -> tuple[int, str]:
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)
    return result.returncode, (result.stdout + result.stderr).strip()


def _config():
    path = ROOT / "circul" / "config.py"
    spec = importlib.util.spec_from_file_location("preflight_config", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _appium_alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/status", timeout=2) as response:
            if response.status != 200:
                return False
            payload = json.load(response)
            return isinstance(payload, dict) and ("value" in payload or "status" in payload)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-appium-stopped", action="store_true")
    args = parser.parse_args()
    config = _config()
    checks: list[tuple[str, str, str]] = []

    def add(name: str, status: str, detail: str = "") -> None:
        checks.append((status, name, detail))

    add("repository", "PASS" if (ROOT / "main.py").exists() else "FAIL", str(ROOT))
    for command in ("java", "adb", "node", "npm", "appium"):
        path = shutil.which(command)
        add(command, "PASS" if path else "FAIL", path or "not found")

    project_python = ROOT / ".venv" / "bin" / "python"
    python = str(project_python) if project_python.exists() else sys.executable
    add("python_runtime", "PASS" if project_python.exists() else "WARN", python)
    probe = "import importlib.util; print([n for n in ('appium','selenium','pandas','openpyxl') if importlib.util.find_spec(n) is None])"
    code, output = _run([python, "-c", probe])
    dependencies_ok = code == 0 and output.splitlines()[-1].strip() == "[]"
    add("python_dependencies", "PASS" if dependencies_ok else "FAIL", output)

    code, output = _run(["adb", "devices"]) if shutil.which("adb") else (127, "adb not found")
    connected = any(config.DEVICE_ID in line and "device" in line and "offline" not in line
                    for line in output.splitlines())
    add("android_device", "PASS" if code == 0 and connected else "FAIL", config.DEVICE_ID)
    add("appium_server", "PASS" if _appium_alive(config.APPIUM_SERVER) else
        ("WARN" if args.allow_appium_stopped else "FAIL"), config.APPIUM_SERVER)

    failed = False
    print("CIRCUL Extraction Agent — preflight")
    print("=" * 72)
    for status, name, detail in checks:
        print(f"{status:5} {name:22} {detail}")
        failed |= status == "FAIL"
    print("=" * 72)
    print("READY" if not failed else "NOT READY")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
