"""Runtime configuration and output filename.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

from datetime import date, timedelta


START_DATE = date(2026, 10, 10)


END_DATE = date(2026, 10, 10)


APPIUM_SERVER = "http://127.0.0.1:4723"


DEVICE_ID = "emulator-5554"


PACKAGE = "com.circul.zg29"


SPLASH_ACTIVITY = "com.zhaoguan.zg29.activity.SplashActivity"


OUTPUT_FILE = (
    f"CIRCUL_DATA_"
    f"{START_DATE.isoformat()}_to_{END_DATE.isoformat()}.xlsx"
)
