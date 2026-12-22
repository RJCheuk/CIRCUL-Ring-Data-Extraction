#!/usr/bin/env python3
"""Bundle local logs and existing UI captures for diagnosis."""

from __future__ import annotations

import argparse
import platform
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-ui-captures", action="store_true")
    args = parser.parse_args()
    output_dir = ROOT / "debug_bundles"
    output_dir.mkdir(exist_ok=True)
    bundle = output_dir / f"circul_debug_{datetime.now():%Y%m%d_%H%M%S}.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("environment.txt", f"platform: {platform.platform()}\npython: {platform.python_version()}\n")
        if (ROOT / "run_logs").exists():
            for path in (ROOT / "run_logs").glob("*.log"):
                archive.write(path, Path("run_logs") / path.name)
        if args.include_ui_captures:
            for pattern in ("debug_*.xml", "debug_*.png", "debug_*.webp", "*_debug.xml", "*_debug.png"):
                for path in ROOT.glob(pattern):
                    if path.is_file():
                        archive.write(path, Path("ui_captures") / path.name)
    print(f"Debug bundle created: {bundle}")
    if args.include_ui_captures:
        print("WARNING: UI captures may contain participant-visible research data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
