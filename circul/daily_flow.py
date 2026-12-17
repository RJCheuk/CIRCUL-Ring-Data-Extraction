"""Daily Flow orchestration, scrolling, deduplication, and reporting.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import time
from appium.webdriver.common.appiumby import AppiumBy

from .bp import enrich_bp_records_with_details, extract_visible_bp_records
from .navigation import get_daily_flow_items
from .sleep import enrich_sleep_records_with_details, extract_visible_sleep_records


def get_daily_flow_signature(driver):
    """
    Used to determine whether a Daily Flow scroll
    actually changed the viewport.
    """

    items = get_daily_flow_items(
        driver
    )

    signature = []

    for item in items:
        try:
            texts = item.find_elements(
                AppiumBy.CLASS_NAME,
                "android.widget.TextView"
            )

            visible_texts = tuple(
                text.text.strip()
                for text in texts
                if text.text.strip()
            )

            rect = item.rect

            signature.append(
                (
                    visible_texts,
                    rect["y"],
                    rect["height"]
                )
            )

        except Exception:
            continue

    return tuple(signature)


def scroll_daily_flow_once(driver):
    """
    Scroll toward older/lower Daily Flow records.

    Return:
        True  -> viewport changed
        False -> bottom reached
    """

    recycler_elements = (
        driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_child_rv"
        )
    )

    if not recycler_elements:
        return False

    recycler = recycler_elements[0]

    before = get_daily_flow_signature(
        driver
    )

    can_scroll_more = (
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId":
                    recycler.id,

                "direction":
                    "down",

                "percent":
                    0.75
            }
        )
    )

    time.sleep(0.8)

    after = get_daily_flow_signature(
        driver
    )

    # The gesture can move to the final screen while returning False.
    if after != before:
        print(
            "Daily Flow viewport changed. "
            f"Can scroll more after move: "
            f"{can_scroll_more}"
        )

        return True

    print(
        "scrollGesture produced no "
        "visible change. Trying "
        "swipe fallback..."
    )

    recycler_elements = (
        driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_child_rv"
        )
    )

    if not recycler_elements:
        return False

    recycler = recycler_elements[0]

    driver.execute_script(
        "mobile: swipeGesture",
        {
            "elementId":
                recycler.id,

            "direction":
                "up",

            "percent":
                0.70
        }
    )

    time.sleep(0.8)

    after_fallback = (
        get_daily_flow_signature(
            driver
        )
    )

    if after_fallback != after:
        print(
            "Swipe fallback moved "
            "Daily Flow."
        )

        return True

    print(
        "Daily Flow did not move. "
        "Bottom reached."
    )

    return False


def extract_all_daily_records(
    driver,
    target_date
):
    """
    Each Daily Flow screen:
        1. Discover BP Forecast summaries
        2. Open each BP Forecast detail and extract template fields
        3. Extract Nap / Sleep tracking summaries
        4. For Sleep tracking, open detail and extract fields
        5. Return to Daily Flow
        6. Deduplicate
        7. Scroll
    """

    all_bp_records = {}
    all_sleep_records = {}

    bp_detail_cache = {}
    sleep_detail_cache = {}

    max_screens = 100

    for screen_number in range(
        1,
        max_screens + 1
    ):
        print("\n" + "=" * 60)

        print(
            f"{target_date.isoformat()} "
            f"- Daily Flow screen "
            f"{screen_number}"
        )

        print("=" * 60)

        # ----------------------------------------------------
        # BP Forecast summary + detail
        # ----------------------------------------------------

        visible_bp_records = (
            extract_visible_bp_records(
                driver,
                target_date
            )
        )

        visible_bp_records = (
            enrich_bp_records_with_details(
                driver,
                target_date,
                visible_bp_records,
                bp_detail_cache
            )
        )

        # ----------------------------------------------------
        # Sleep summary
        # ----------------------------------------------------

        visible_sleep_records = (
            extract_visible_sleep_records(
                driver,
                target_date
            )
        )

        # ----------------------------------------------------
        # Sleep tracking detail
        # ----------------------------------------------------

        visible_sleep_records = (
            enrich_sleep_records_with_details(
                driver,
                target_date,
                visible_sleep_records,
                sleep_detail_cache
            )
        )

        # ----------------------------------------------------
        # Deduplicate BP Forecast
        # ----------------------------------------------------

        before_bp_count = len(
            all_bp_records
        )

        for record in visible_bp_records:
            key = (
                record["date"],
                record["time"],
                record["sbp"],
                record["dbp"]
            )

            existing = (
                all_bp_records
                .get(key)
            )

            if existing is None:
                all_bp_records[
                    key
                ] = record

            elif (
                existing.get(
                    "detail_status"
                )
                not in {
                    "Extracted",
                    "Partial"
                }
                and
                record.get(
                    "detail_status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            ):
                all_bp_records[
                    key
                ] = record

        after_bp_count = len(
            all_bp_records
        )

        new_bp_count = (
            after_bp_count
            - before_bp_count
        )

        # ----------------------------------------------------
        # Deduplicate Sleep
        # ----------------------------------------------------

        before_sleep_count = len(
            all_sleep_records
        )

        for record in visible_sleep_records:
            key = (
                record["date"],
                record["time"],
                record["type"],
                record["duration"]
            )

            existing = (
                all_sleep_records
                .get(key)
            )

            # Prefer the version with successfully extracted detail.
            if existing is None:
                all_sleep_records[
                    key
                ] = record

            elif (
                existing.get(
                    "detail_status"
                )
                != "Extracted"
                and
                record.get(
                    "detail_status"
                )
                == "Extracted"
            ):
                all_sleep_records[
                    key
                ] = record

        after_sleep_count = len(
            all_sleep_records
        )

        new_sleep_count = (
            after_sleep_count
            - before_sleep_count
        )

        print(
            f"New BP Forecast records on screen: "
            f"{new_bp_count}"
        )

        print(
            f"Total unique BP Forecast records: "
            f"{after_bp_count}"
        )

        print(
            f"New sleep records on screen: "
            f"{new_sleep_count}"
        )

        print(
            f"Total unique sleep records: "
            f"{after_sleep_count}"
        )

        # ----------------------------------------------------
        # Scroll Daily Flow
        # ----------------------------------------------------

        moved = scroll_daily_flow_once(
            driver
        )

        if not moved:
            break

    else:
        print(
            "WARNING: max_screens reached."
        )

    bp_records = list(
        all_bp_records.values()
    )

    sleep_records = list(
        all_sleep_records.values()
    )

    bp_records.sort(
        key=lambda record:
            record.get(
                "time",
                ""
            )
    )

    sleep_records.sort(
        key=lambda record:
            record["time"]
    )

    return (
        bp_records,
        sleep_records
    )


def deduplicate_bp_records(records):
    unique = {}

    for record in records:
        key = (
            record["date"],
            record.get("time"),
            record.get("sbp"),
            record.get("dbp")
        )

        existing = unique.get(
            key
        )

        if existing is None:
            unique[key] = record

        elif (
            existing.get(
                "detail_status"
            )
            not in {
                "Extracted",
                "Partial"
            }
            and
            record.get(
                "detail_status"
            )
            in {
                "Extracted",
                "Partial"
            }
        ):
            unique[key] = record

    return list(
        unique.values()
    )


def deduplicate_sleep_records(records):
    unique = {}

    for record in records:
        key = (
            record["date"],
            record["time"],
            record["type"],
            record["duration"]
        )

        existing = unique.get(
            key
        )

        if existing is None:
            unique[key] = record

        elif (
            existing.get(
                "detail_status"
            )
            != "Extracted"
            and
            record.get(
                "detail_status"
            )
            == "Extracted"
        ):
            unique[key] = record

    return list(
        unique.values()
    )


def count_day_records(
    bp_records,
    sleep_records
):
    forecast_count = sum(
        1
        for record in bp_records
        if record.get(
            "type"
        ) == "BP Forecast"
    )

    nap_count = sum(
        1
        for record in sleep_records
        if (
            record.get(
                "type",
                ""
            )
            .lower()
            == "nap"
        )
    )

    sleep_tracking_count = sum(
        1
        for record in sleep_records
        if (
            record.get(
                "type",
                ""
            )
            .lower()
            == "sleep tracking"
        )
    )

    sleep_apnea_count = sum(
        1
        for record in sleep_records
        if (
            record.get(
                "type",
                ""
            )
            .lower()
            == "sleep apnea"
        )
    )

    sleep_detail_count = sum(
        1
        for record in sleep_records
        if (
            record.get(
                "detail_status"
            )
            == "Extracted"
        )
    )

    return {
        "forecast":
            forecast_count,

        # Kept at zero for compatibility with older defaults.
        "calibration":
            0,

        "nap":
            nap_count,

        "sleep_tracking":
            sleep_tracking_count,

        "sleep_apnea":
            sleep_apnea_count,

        "sleep_detail":
            sleep_detail_count
    }


def print_day_results(
    target_date,
    bp_records,
    sleep_records
):
    print("\n")
    print("=" * 70)

    print(
        f"DAILY EXTRACTION RESULTS "
        f"- {target_date.isoformat()}"
    )

    print("=" * 70)

    print("\nBP Forecast Records:")

    if not bp_records:
        print(
            "No BP Forecast records found."
        )

    else:
        for record in bp_records:
            print(
                f"{record['date']}  "
                f"BP Forecast  "
                f"SBP={record.get('sbp')} "
                f"@ {record.get('sbp_measurement_time')}  "
                f"DBP={record.get('dbp')} "
                f"@ {record.get('dbp_measurement_time')}  "
                f"Recent Calibration="
                f"{record.get('recent_calibration_before')} "
                f"-> "
                f"{record.get('recent_calibration_after')} "
                f"@ "
                f"{record.get('recent_calibration_datetime')}  "
                f"Detail={record.get('detail_status')}"
            )

    print("\nSleep Records:")

    if not sleep_records:
        print(
            "No Nap, Sleep tracking, or "
            "Sleep Apnea records found."
        )

    else:
        for record in sleep_records:
            print(
                f"{record['date']}  "
                f"{record.get('time') or ''}  "
                f"{record['type']}  "
                f"Duration="
                f"{record.get('duration') or ''}  "
                f"Detail="
                f"{record.get('detail_status')}"
            )

            if (
                record.get(
                    "type",
                    ""
                )
                .lower()
                == "sleep apnea"
                and
                record.get(
                    "detail_status"
                )
                == "Extracted"
            ):
                print(
                    f"    ODI={record.get('odi')}  "
                    f"Avg SpO2={record.get('avg_spo2')}  "
                    f"Apnea counts="
                    f"{record.get('apnea_counts')}"
                )

    counts = count_day_records(
        bp_records,
        sleep_records
    )

    print("\n" + "-" * 70)

    print(
        f"BP Forecasts: "
        f"{counts['forecast']}"
    )

    print(
        f"Naps: "
        f"{counts['nap']}"
    )

    print(
        f"Sleep tracking records: "
        f"{counts['sleep_tracking']}"
    )

    print(
        f"Sleep Apnea records: "
        f"{counts['sleep_apnea']}"
    )

    print(
        f"Sleep details extracted: "
        f"{counts['sleep_detail']}"
    )
