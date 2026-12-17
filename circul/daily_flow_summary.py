"""Independent Daily Flow short-summary extraction.

This module intentionally does not open any Daily Flow card detail page.
It revisits Daily Flow as its own extraction phase and reads only the values
already displayed on each summary card.

Collected card families:
    - BP Forecasts
    - BP Calibration
    - Physical activity (Auto detected and any named workout type)
    - Sleep tracking
    - Sleep Apnea
    - Nap

The extracted records are written to the dedicated "Daily Flow" worksheet by
excel_export.py. Existing BP/Sleep/Activity/Nap detail workflows are untouched.
"""

import time

from appium.webdriver.common.appiumby import AppiumBy

from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .navigation import get_daily_flow_items, open_daily_flow


# Stable resource IDs observed in CIRCUL's Daily Flow hierarchy.
BLOOD_IDS = {
    "title": "com.circul.zg29:id/daily_flow_blood_title",
    "time": "com.circul.zg29:id/daily_flow_blood_time",
    "sbp": "com.circul.zg29:id/daily_flow_blood_sbp",
    "dbp": "com.circul.zg29:id/daily_flow_blood_dbp",
}

SPORT_IDS = {
    "title": "com.circul.zg29:id/daily_flow_sport_title",
    "time": "com.circul.zg29:id/daily_flow_sport_time",
    "duration": "com.circul.zg29:id/daily_flow_sport_duration",
    "hr": "com.circul.zg29:id/daily_flow_sport_pr",
    "steps": "com.circul.zg29:id/daily_flow_sport_step",
    "kcal": "com.circul.zg29:id/daily_flow_sport_cal",
}

SLEEP_IDS = {
    "title": "com.circul.zg29:id/daily_flow_sleep_title",
    "time": "com.circul.zg29:id/daily_flow_sleep_time",
    "duration": "com.circul.zg29:id/daily_flow_sleep_duration",
    "hr": "com.circul.zg29:id/daily_flow_sleep_pr",
    # CIRCUL reuses these two positions by card type:
    #   Sleep tracking / Nap -> HRV, Recovery
    #   Sleep Apnea          -> SpO2, ODI
    "slot3": "com.circul.zg29:id/daily_flow_sleep_o2",
    "slot4": "com.circul.zg29:id/daily_flow_sleep_odi",
}

DAILY_FLOW_RECYCLER_ID = "com.circul.zg29:id/daily_flow_child_rv"


def _optional_text(item, resource_id):
    """Return stripped text from one child resource-id, or None."""
    try:
        elements = item.find_elements(
            AppiumBy.ID,
            resource_id,
        )
    except Exception:
        return None

    for element in elements:
        try:
            text = (element.text or "").strip()
        except Exception:
            continue

        if text:
            return text

    return None


def _extract_summary_record(item, target_date):
    """Parse one clickable Daily Flow row into a short-summary record."""
    date_text = target_date.isoformat()

    # --------------------------------------------------------
    # BP Forecasts / BP Calibration
    # --------------------------------------------------------
    blood_title = _optional_text(item, BLOOD_IDS["title"])

    if blood_title:
        normalized = blood_title.strip().lower()

        if normalized in {
            "bp forecasts",
            "bp forecast",
            "bp calibration",
        }:
            category = (
                "BP Forecasts"
                if "forecast" in normalized
                else "BP Calibration"
            )

            return {
                "category": category,
                "title": blood_title,
                "date": date_text,
                "time": _optional_text(item, BLOOD_IDS["time"]),
                "sbp": _optional_text(item, BLOOD_IDS["sbp"]),
                "dbp": _optional_text(item, BLOOD_IDS["dbp"]),
            }

    # --------------------------------------------------------
    # Physical activity
    # --------------------------------------------------------
    sport_title = _optional_text(item, SPORT_IDS["title"])

    if sport_title:
        return {
            "category": "Physical Activity",
            "title": sport_title,
            "date": date_text,
            # The Daily Flow summary card exposes one event time rather than
            # both endpoints. Preserve exactly what the card displays instead
            # of inventing a derived start/end interval.
            "time_range": _optional_text(item, SPORT_IDS["time"]),
            "time_workout": _optional_text(item, SPORT_IDS["duration"]),
            "hr": _optional_text(item, SPORT_IDS["hr"]),
            "steps": _optional_text(item, SPORT_IDS["steps"]),
            "kcal": _optional_text(item, SPORT_IDS["kcal"]),
        }

    # --------------------------------------------------------
    # Sleep tracking / Sleep Apnea / Nap
    # --------------------------------------------------------
    sleep_title = _optional_text(item, SLEEP_IDS["title"])

    if sleep_title:
        normalized = sleep_title.strip().lower()

        if normalized not in {
            "sleep tracking",
            "sleep apnea",
            "nap",
        }:
            return None

        slot3 = _optional_text(item, SLEEP_IDS["slot3"])
        slot4 = _optional_text(item, SLEEP_IDS["slot4"])

        record = {
            "category": (
                "Nap"
                if normalized == "nap"
                else "Sleep tracking / Sleep Apnea"
            ),
            "title": sleep_title,
            "date": date_text,
            "time": _optional_text(
                item,
                SLEEP_IDS["duration"]
            ),

            "event_time": _optional_text(
                item,
                SLEEP_IDS["time"]
            ),

            "hr": _optional_text(item, SLEEP_IDS["hr"]),
            "hrv": None,
            "recovery": None,
            "spo2": None,
            "odi": None,
        }

        if normalized == "sleep apnea":
            record["spo2"] = slot3
            record["odi"] = slot4
        else:
            record["hrv"] = slot3
            record["recovery"] = slot4

        return record

    # Goal rows / reminders / other Daily Flow rows are intentionally ignored.
    return None


def _record_key(record):
    """Stable event-level deduplication key across overlapping viewports."""
    if record["category"] in {
        "BP Forecasts",
        "BP Calibration",
    }:
        return (
            record["category"],
            record.get("date"),
            record.get("time"),
            record.get("sbp"),
            record.get("dbp"),
        )

    if record["category"] == "Physical Activity":
        return (
            record["category"],
            record.get("title"),
            record.get("date"),
            record.get("time_range"),
            record.get("time_workout"),
            record.get("hr"),
            record.get("steps"),
            record.get("kcal"),
        )

    return (
        record["category"],
        record.get("title"),
        record.get("date"),
        record.get("event_time"),
        record.get("time"),
        record.get("hr"),
        record.get("hrv"),
        record.get("recovery"),
        record.get("spo2"),
        record.get("odi"),
    )


def _daily_flow_signature(driver):
    signature = []

    for item in get_daily_flow_items(driver):
        try:
            rect = item.rect
            texts = item.find_elements(
                AppiumBy.CLASS_NAME,
                "android.widget.TextView",
            )
            visible_texts = tuple(
                (element.text or "").strip()
                for element in texts
                if (element.text or "").strip()
            )
            signature.append(
                (
                    visible_texts,
                    rect.get("y"),
                    rect.get("height"),
                )
            )
        except Exception:
            continue

    return tuple(signature)


def _scroll_daily_flow_once(driver):
    """Scroll one viewport down without clicking any summary card."""
    recyclers = driver.find_elements(
        AppiumBy.ID,
        DAILY_FLOW_RECYCLER_ID,
    )

    if not recyclers:
        return False

    recycler = recyclers[0]
    before = _daily_flow_signature(driver)

    try:
        can_scroll_more = driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId": recycler.id,
                "direction": "down",
                "percent": 0.75,
            },
        )
    except Exception:
        can_scroll_more = False

    time.sleep(0.7)
    after = _daily_flow_signature(driver)

    if after != before:
        return True

    # Same fallback used by the validated Daily Flow phase.
    recyclers = driver.find_elements(
        AppiumBy.ID,
        DAILY_FLOW_RECYCLER_ID,
    )

    if not recyclers:
        return False

    try:
        driver.execute_script(
            "mobile: swipeGesture",
            {
                "elementId": recyclers[0].id,
                "direction": "up",
                "percent": 0.70,
            },
        )
    except Exception:
        return False

    time.sleep(0.7)
    after_fallback = _daily_flow_signature(driver)

    if after_fallback != after:
        return True

    return bool(can_scroll_more and after_fallback != before)


def _extract_current_date(driver, target_date):
    unique = {}

    for screen_number in range(1, 101):
        items = get_daily_flow_items(driver)
        found_this_screen = 0

        for item in items:
            record = _extract_summary_record(
                item,
                target_date,
            )

            if record is None:
                continue

            unique[_record_key(record)] = record
            found_this_screen += 1

        print(
            f"Daily Flow Summary {target_date.isoformat()} "
            f"screen {screen_number}: "
            f"parsed={found_this_screen}, unique={len(unique)}"
        )

        if not _scroll_daily_flow_once(driver):
            break

    records = list(unique.values())
    records.sort(
        key=lambda record: (
            record.get("date") or "",
            record.get("event_time")
            or record.get("time_range")
            or record.get("time")
            or "",
            record.get("category") or "",
            record.get("title") or "",
        )
    )

    return records


def extract_all_daily_flow_summary_records(driver, wait):
    """Independent phase: revisit Daily Flow and collect summary cards only."""
    print("\n")
    print("#" * 70)
    print("STARTING DAILY FLOW SUMMARY EXTRACTION PHASE")
    print("#" * 70)

    all_records = []

    open_daily_flow(driver)

    for target_date in date_range(
        START_DATE,
        END_DATE,
    ):
        print("\n" + "=" * 60)
        print(
            f"PROCESSING DAILY FLOW SUMMARY DATE: "
            f"{target_date.isoformat()}"
        )
        print("=" * 60)

        open_calendar(
            driver,
            wait,
        )

        select_date(
            driver,
            wait,
            target_date,
        )

        time.sleep(1.0)

        day_records = _extract_current_date(
            driver,
            target_date,
        )

        all_records.extend(day_records)

        category_counts = {}
        for record in day_records:
            category = record.get("category", "Unknown")
            category_counts[category] = category_counts.get(category, 0) + 1

        print(
            f"Daily Flow Summary extracted for {target_date.isoformat()}: "
            f"{len(day_records)} card(s)"
        )

        for category, count in sorted(category_counts.items()):
            print(f"  {category}: {count}")

    # One last cross-date deduplication pass.
    unique = {
        _record_key(record): record
        for record in all_records
    }

    records = list(unique.values())
    records.sort(
        key=lambda record: (
            record.get("date") or "",
            record.get("event_time")
            or record.get("time_range")
            or record.get("time")
            or "",
            record.get("category") or "",
            record.get("title") or "",
        )
    )

    print(
        f"\nTotal Daily Flow summary cards extracted: {len(records)}"
    )

    return records
