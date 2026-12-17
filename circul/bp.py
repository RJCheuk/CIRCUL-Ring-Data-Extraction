"""BP Forecast discovery, detail extraction, and enrichment.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import re
import time
from appium.webdriver.common.appiumby import AppiumBy

from .navigation import get_daily_flow_items, open_daily_flow
from .ui_helpers import get_optional_text_by_id


def extract_visible_bp_records(
    driver,
    target_date
):
    """
    Discover BP Forecast cards currently visible in Daily Flow.

    The Daily Flow summary values are kept as a fallback and as
    the logical identity used to re-find the card after navigation.
    The full BP record is enriched from the BP forecasts detail page.
    """

    records = []

    items = get_daily_flow_items(
        driver
    )

    print(
        f"\nVisible Daily Flow items: "
        f"{len(items)}"
    )

    for item in items:
        titles = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_blood_title"
        )

        if not titles:
            continue

        title = titles[0].text.strip()

        print(
            f"Blood item found: {title}"
        )

        # The requested BP workflow now focuses only on BP Forecast.
        if title.lower() != "bp forecasts":
            print(
                f"Skipping {title} "
                "(BP Forecast only)."
            )
            continue

        try:
            time_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_time"
                )
                .text
                .strip()
            )

            sbp_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_sbp"
                )
                .text
                .strip()
            )

            dbp_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_dbp"
                )
                .text
                .strip()
            )

            record = {
                "date":
                    target_date.isoformat(),

                # Internal identity / fallback fields.
                "time":
                    time_text,

                "type":
                    "BP Forecast",

                # New BP Forecast template fields.
                "sbp":
                    int(sbp_text),

                "sbp_measurement_time":
                    time_text,

                "sbp_last_calibration_datetime":
                    None,

                "dbp":
                    int(dbp_text),

                "dbp_measurement_time":
                    time_text,

                "dbp_last_calibration_datetime":
                    None,

                "recent_calibration_before":
                    None,

                "recent_calibration_after":
                    None,

                "recent_calibration_datetime":
                    None,

                "detail_status":
                    "Pending"
            }

            records.append(
                record
            )

            print(
                f"BP Forecast summary found: "
                f"{time_text} | "
                f"SBP={sbp_text} | "
                f"DBP={dbp_text}"
            )

        except Exception as error:
            print(
                "Could not parse BP Forecast "
                "summary:",
                error
            )

    return records


def parse_bp_measurement_time(text):
    """
    Convert:
        "21:02  Measurement"
    to:
        "21:02"
    """

    if not text:
        return None

    text = text.strip()

    match = re.match(
        r"(\d{1,2}:\d{2})",
        text
    )

    if match:
        return match.group(1)

    return text.replace(
        "Measurement",
        ""
    ).strip()


def collect_current_bp_forecast_view(
    driver,
    detail
):
    """
    Collect any BP Forecast detail values currently exposed
    in the Android UI hierarchy.
    """

    # --------------------------------------------------------
    # Detail page date
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "pressure_date"
    )

    if value:
        detail[
            "detail_date_display"
        ] = value.strip()

    # --------------------------------------------------------
    # SBP
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sbp_value"
    )

    if value:
        try:
            detail["sbp"] = int(
                value.strip()
            )
        except ValueError:
            detail["sbp"] = value.strip()

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sbp_time"
    )

    if value:
        detail[
            "sbp_measurement_time"
        ] = parse_bp_measurement_time(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sbp_calibration_time"
    )

    if value:
        detail[
            "sbp_last_calibration_datetime"
        ] = value.strip()

    # --------------------------------------------------------
    # DBP
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "dbp_value"
    )

    if value:
        try:
            detail["dbp"] = int(
                value.strip()
            )
        except ValueError:
            detail["dbp"] = value.strip()

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "dbp_time"
    )

    if value:
        detail[
            "dbp_measurement_time"
        ] = parse_bp_measurement_time(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "dbp_calibration_time"
    )

    if value:
        detail[
            "dbp_last_calibration_datetime"
        ] = value.strip()

    # --------------------------------------------------------
    # Recent Calibration
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "calibration_before_measuring_value"
    )

    if value:
        detail[
            "recent_calibration_before"
        ] = value.strip()

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "calibration_after_value"
    )

    if value:
        detail[
            "recent_calibration_after"
        ] = value.strip()

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "calibration_record_date"
    )

    if value:
        detail[
            "recent_calibration_datetime"
        ] = value.strip()


def extract_bp_forecast_detail(
    driver,
    target_date
):
    """
    Extract the new BP forecasts detail page:

        SBP
            value
            measurement time
            last calibration datetime

        DBP
            value
            measurement time
            last calibration datetime

        Recent Calibration
            before
            after
            datetime
    """

    detail = {
        "detail_date_display":
            None,

        "sbp":
            None,

        "sbp_measurement_time":
            None,

        "sbp_last_calibration_datetime":
            None,

        "dbp":
            None,

        "dbp_measurement_time":
            None,

        "dbp_last_calibration_datetime":
            None,

        "recent_calibration_before":
            None,

        "recent_calibration_after":
            None,

        "recent_calibration_datetime":
            None,

        "detail_status":
            "Pending"
    }

    max_scrolls = 10

    for scroll_number in range(
        max_scrolls
    ):
        # Read the current viewport before moving.
        collect_current_bp_forecast_view(
            driver,
            detail
        )

        scroll_views = (
            driver.find_elements(
                AppiumBy.CLASS_NAME,
                "android.widget.ScrollView"
            )
        )

        if not scroll_views:
            break

        scroll_view = scroll_views[0]

        before = driver.page_source

        can_scroll_more = (
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId":
                        scroll_view.id,

                    "direction":
                        "down",

                    "percent":
                        0.35
                }
            )
        )

        time.sleep(0.5)

        after = driver.page_source

        if after == before:
            break

        print(
            f"BP Forecast detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        # The final gesture can move while returning False.
        if not can_scroll_more:
            continue

    # Read the last viewport as well.
    collect_current_bp_forecast_view(
        driver,
        detail
    )

    required_fields = [
        "sbp",
        "sbp_measurement_time",
        "sbp_last_calibration_datetime",
        "dbp",
        "dbp_measurement_time",
        "dbp_last_calibration_datetime",
        "recent_calibration_before",
        "recent_calibration_after",
        "recent_calibration_datetime"
    ]

    found_count = sum(
        1
        for field in required_fields
        if detail.get(field) not in {
            None,
            ""
        }
    )

    if found_count == len(
        required_fields
    ):
        detail[
            "detail_status"
        ] = "Extracted"

    elif found_count > 0:
        detail[
            "detail_status"
        ] = "Partial"

    else:
        detail[
            "detail_status"
        ] = "No Data"

    # Validate that the detail page is on the requested date.
    expected_date_display = (
        f"{target_date.strftime('%b')} "
        f"{target_date.day}, "
        f"{target_date.year}"
    )

    actual_date_display = detail.get(
        "detail_date_display"
    )

    # Normalize optional zero-padding in the day number.
    # Example:
    #     "Sep 07, 2026" -> "Sep 7, 2026"
    def normalize_display_date(value):
        if not value:
            return value

        return re.sub(
            r"\\b0([1-9])(?=,)",
            r"\\1",
            value.strip()
        )

    if (
        actual_date_display
        and
        normalize_display_date(
            actual_date_display
        )
        != normalize_display_date(
            expected_date_display
        )
    ):
        print(
            "WARNING: BP Forecast detail date "
            "does not match target date. "
            f"Expected {expected_date_display}, "
            f"found {actual_date_display}."
        )

        detail[
            "detail_status"
        ] = "Date mismatch"

    print(
        "\nBP Forecast detail extracted:"
    )

    for key, value in detail.items():
        print(
            f"  {key}: {value}"
        )

    return detail


def find_bp_forecast_card(
    driver,
    record
):
    """
    Re-find the BP Forecast card after returning from another page.

    Match by:
        title
        time
        SBP
        DBP
    """

    items = get_daily_flow_items(
        driver
    )

    for item in items:
        title_elements = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_blood_title"
        )

        if not title_elements:
            continue

        title_text = (
            title_elements[0]
            .text
            .strip()
        )

        if (
            title_text.lower()
            != "bp forecasts"
        ):
            continue

        try:
            time_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_time"
                )
                .text
                .strip()
            )

            sbp_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_sbp"
                )
                .text
                .strip()
            )

            dbp_text = (
                item.find_element(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "daily_flow_blood_dbp"
                )
                .text
                .strip()
            )

            if (
                time_text
                == record["time"]
                and
                str(sbp_text)
                == str(record["sbp"])
                and
                str(dbp_text)
                == str(record["dbp"])
            ):
                return item

        except Exception:
            continue

    return None


def is_bp_forecast_detail_open(
    driver
):
    """
    Robust BP-detail detection.

    Do not rely on one title element only. Depending on UI timing,
    bar_start_text can be late or temporarily absent even when the
    BP detail page has already opened.
    """

    title = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "bar_start_text"
    )

    if title == "BP forecasts":
        return True

    pressure_date = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "pressure_date"
    )

    sbp_value = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "sbp_value"
    )

    dbp_value = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "dbp_value"
    )

    return bool(
        pressure_date
        or (
            sbp_value
            and dbp_value
        )
    )


def wait_for_bp_forecast_detail(
    driver,
    timeout=12
):
    """
    Poll with find_elements rather than Selenium's single-element
    expected condition. This avoids an Appium NoSuchElementError
    aborting the wait during page transitions.
    """

    deadline = (
        time.time()
        + timeout
    )

    while time.time() < deadline:

        try:
            if is_bp_forecast_detail_open(
                driver
            ):
                return True

        except Exception:
            # During Android page transitions the hierarchy can be
            # temporarily unavailable. Retry rather than abort.
            pass

        time.sleep(0.35)

    return False


def click_bp_forecast_card(
    driver,
    card
):
    """
    Click the BP Forecast card with a coordinate fallback.
    """

    try:
        card.click()
        return

    except Exception:
        rect = card.rect

        driver.execute_script(
            "mobile: clickGesture",
            {
                "x":
                    rect["x"]
                    + rect["width"] // 2,

                "y":
                    rect["y"]
                    + rect["height"] // 2
            }
        )


def ensure_daily_flow_after_bp_detail(
    driver
):
    """
    Best-effort recovery to Daily Flow.

    IMPORTANT:
    Cleanup/navigation failure must not abort the whole batch after
    one BP detail problem. BP summary SBP/DBP are still preserved.
    """

    daily_flow_id = (
        "com.circul.zg29:id/"
        "daily_flow_child_rv"
    )

    try:
        if driver.find_elements(
            AppiumBy.ID,
            daily_flow_id
        ):
            return True

    except Exception:
        pass

    # Try page back / toolbar back a few times.
    for _ in range(3):

        try:
            back_buttons = driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "bar_back"
            )

            if back_buttons:
                try:
                    back_buttons[0].click()

                except Exception:
                    driver.back()

            else:
                driver.back()

        except Exception:
            try:
                driver.back()
            except Exception:
                pass

        # Wait by polling find_elements instead of a strict wait.
        deadline = time.time() + 5

        while time.time() < deadline:

            try:
                if driver.find_elements(
                    AppiumBy.ID,
                    daily_flow_id
                ):
                    print(
                        "Returned to Daily Flow "
                        "from BP Forecast detail."
                    )
                    return True

            except Exception:
                pass

            time.sleep(0.35)

    # Last resort: use the existing robust bottom-tab navigation.
    try:
        open_daily_flow(
            driver
        )

        if driver.find_elements(
            AppiumBy.ID,
            daily_flow_id
        ):
            print(
                "Recovered Daily Flow using "
                "bottom navigation."
            )
            return True

    except Exception as recovery_error:
        print(
            "WARNING: Could not fully recover "
            "Daily Flow after BP detail:",
            recovery_error
        )

    return False


def extract_detail_for_bp_record(
    driver,
    target_date,
    record
):
    """
    Open one Daily Flow BP Forecast card, extract detail fields,
    and return safely to Daily Flow.

    A failed detail-page open no longer aborts the whole date range:
    the Daily Flow summary SBP/DBP remain available as fallback.
    """

    print(
        f"\nOpening BP Forecast detail: "
        f"{record['time']}"
    )

    card = find_bp_forecast_card(
        driver,
        record
    )

    if card is None:
        record[
            "detail_status"
        ] = "Daily Flow card not found"

        print(
            "WARNING: Could not re-find "
            "BP Forecast card."
        )

        return record

    try:
        click_bp_forecast_card(
            driver,
            card
        )

        opened = wait_for_bp_forecast_detail(
            driver,
            timeout=12
        )

        if not opened:
            raise RuntimeError(
                "BP Forecast card was clicked, "
                "but BP forecasts detail was not "
                "detected within 12 seconds."
            )

        title = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            "bar_start_text"
        )

        print(
            "BP forecasts detail opened."
            + (
                f" Title={title}"
                if title
                else ""
            )
        )

        detail = extract_bp_forecast_detail(
            driver,
            target_date
        )

        record.update(
            detail
        )

    except Exception as error:
        print(
            "ERROR while extracting "
            "BP Forecast detail:",
            type(error).__name__,
            error
        )

        record[
            "detail_status"
        ] = (
            "Detail extraction failed: "
            f"{type(error).__name__}"
        )

        safe_time = (
            record["time"]
            .replace(":", "-")
        )

        try:
            driver.save_screenshot(
                f"debug_bp_forecast_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}.png"
            )

            with open(
                f"debug_bp_forecast_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}.xml",
                "w",
                encoding="utf-8"
            ) as file:
                file.write(
                    driver.page_source
                )

            print(
                "BP detail debug files saved."
            )

        except Exception:
            pass

    finally:
        # Never let cleanup itself kill the full batch.
        try:
            recovered = ensure_daily_flow_after_bp_detail(
                driver
            )

            if not recovered:
                print(
                    "WARNING: Daily Flow recovery "
                    "was not confirmed after BP detail."
                )

        except Exception as recovery_error:
            print(
                "WARNING: BP cleanup/recovery failed:",
                type(recovery_error).__name__,
                recovery_error
            )

    return record


def enrich_bp_records_with_details(
    driver,
    target_date,
    records,
    detail_cache
):
    """
    Add BP Forecast detail data to visible Daily Flow records.

    detail_cache prevents reopening the same BP Forecast when
    consecutive Daily Flow screens overlap.
    """

    enriched = []

    detail_fields = (
        "detail_date_display",
        "sbp",
        "sbp_measurement_time",
        "sbp_last_calibration_datetime",
        "dbp",
        "dbp_measurement_time",
        "dbp_last_calibration_datetime",
        "recent_calibration_before",
        "recent_calibration_after",
        "recent_calibration_datetime",
        "detail_status"
    )

    for record in records:
        key = (
            record["date"],
            record["time"],
            record["sbp"],
            record["dbp"]
        )

        if key in detail_cache:
            record.update(
                detail_cache[key]
            )

            enriched.append(
                record
            )

            continue

        record = extract_detail_for_bp_record(
            driver,
            target_date,
            record
        )

        if record.get(
            "detail_status"
        ) in {
            "Extracted",
            "Partial",
            "Date mismatch"
        }:
            detail_cache[key] = {
                field: record.get(field)
                for field in detail_fields
            }

        enriched.append(
            record
        )

    return enriched
