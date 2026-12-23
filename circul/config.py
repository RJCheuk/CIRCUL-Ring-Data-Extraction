"""Runtime configuration shared by the production engine and Agent tools."""

from __future__ import annotations

import os
from datetime import date


DEFAULT_START_DATE = date(2026, 10, 10)
DEFAULT_END_DATE = date(2026, 10, 10)


def _date_from_env(name: str, default: date) -> date:
    value = os.getenv(name)
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must use YYYY-MM-DD; received {value!r}.") from exc


START_DATE = _date_from_env("CIRCUL_START_DATE", DEFAULT_START_DATE)
END_DATE = _date_from_env("CIRCUL_END_DATE", DEFAULT_END_DATE)
if START_DATE > END_DATE:
    raise ValueError("START_DATE cannot be after END_DATE.")

APPIUM_SERVER = os.getenv("CIRCUL_APPIUM_SERVER", "http://127.0.0.1:4723")
DEVICE_ID = os.getenv("CIRCUL_DEVICE_ID", "emulator-5554")
PACKAGE = os.getenv("CIRCUL_PACKAGE", "com.circul.zg29")
SPLASH_ACTIVITY = os.getenv(
    "CIRCUL_SPLASH_ACTIVITY",
    "com.zhaoguan.zg29.activity.SplashActivity",
)
OUTPUT_FILE = os.getenv(
    "CIRCUL_OUTPUT_FILE",
    f"CIRCUL_DATA_{START_DATE.isoformat()}_to_{END_DATE.isoformat()}.xlsx",
)
