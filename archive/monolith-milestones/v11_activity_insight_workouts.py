import re
import xml.etree.ElementTree as ET
import calendar
import copy
import time
from datetime import date, timedelta

import pandas as pd

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from openpyxl.styles import (
    PatternFill,
    Font,
    Alignment,
    Border,
    Side
)

from openpyxl.utils import (
    get_column_letter
)


# ============================================================
# Configuration
# ============================================================

START_DATE = date(2026, 9, 6)
END_DATE = date(2026, 9, 6)

APPIUM_SERVER = "http://127.0.0.1:4723"
DEVICE_ID = "emulator-5554"

PACKAGE = "com.circul.zg29"
SPLASH_ACTIVITY = "com.zhaoguan.zg29.activity.SplashActivity"

OUTPUT_FILE = (
    f"CIRCUL_DATA_"
    f"{START_DATE.isoformat()}_to_{END_DATE.isoformat()}.xlsx"
)


# ============================================================
# Appium Driver
# ============================================================

def create_driver():
    options = UiAutomator2Options()

    options.set_capability("platformName", "Android")
    options.set_capability("appium:automationName", "UiAutomator2")
    options.set_capability("appium:udid", DEVICE_ID)
    options.set_capability("appium:appPackage", PACKAGE)
    options.set_capability("appium:appActivity", SPLASH_ACTIVITY)
    options.set_capability(
        "appium:appWaitActivity",
        "com.zhaoguan.zg29.activity.*"
    )

    # Preserve existing CIRCUL login/session.
    options.set_capability("appium:noReset", True)

    print("Connecting to Appium...")

    driver = webdriver.Remote(
        APPIUM_SERVER,
        options=options
    )

    print("Connected!")

    return driver


# ============================================================
# Date Range
# ============================================================

def date_range(start_date, end_date):
    if start_date > end_date:
        raise ValueError(
            "START_DATE cannot be after END_DATE."
        )

    current = start_date

    while current <= end_date:
        yield current
        current += timedelta(days=1)


# ============================================================
# Navigate to Daily Flow
# ============================================================

def open_daily_flow(driver):
    """
    Find Daily Flow.

    If CIRCUL starts on another page, press Back until
    the bottom navigation becomes available.
    """

    daily_flow_id = (
        "com.circul.zg29:id/"
        "tab_daily_flow_linear"
    )

    max_back_attempts = 5

    for attempt in range(max_back_attempts + 1):
        elements = driver.find_elements(
            AppiumBy.ID,
            daily_flow_id
        )

        if elements:
            elements[0].click()

            print("Daily Flow opened.")

            time.sleep(2)

            return

        if attempt < max_back_attempts:
            print(
                "Daily Flow tab not visible. "
                "Pressing Back..."
            )

            driver.back()

            time.sleep(1)

    raise RuntimeError(
        "Could not navigate to Daily Flow."
    )


# ============================================================
# Calendar
# ============================================================

def open_calendar(driver, wait):
    """
    Open Calendar using the icon beside the selected date.
    """

    calendar_icon = wait.until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/tab_sleep_img"
            )
        )
    )

    rect = calendar_icon.rect

    x = rect["x"] + rect["width"] // 2
    y = rect["y"] + rect["height"] // 2

    driver.execute_script(
        "mobile: clickGesture",
        {
            "x": x,
            "y": y
        }
    )

    print("Calendar opened.")

    time.sleep(2)


def find_month_container(
    driver,
    wait,
    target_date
):
    month_name = target_date.strftime(
        "%B %Y"
    )

    print(
        f"Looking for month: "
        f"{month_name}"
    )

    month_title = wait.until(
        EC.presence_of_element_located(
            (
                AppiumBy.XPATH,
                f'//android.widget.TextView'
                f'[@text="{month_name}"]'
            )
        )
    )

    month_container = wait.until(
        EC.presence_of_element_located(
            (
                AppiumBy.XPATH,
                f'//android.widget.TextView'
                f'[@text="{month_name}"]'
                '/following-sibling::'
                'android.widget.FrameLayout'
                '[@resource-id="'
                'com.circul.zg29:id/'
                'month_container"]'
            )
        )
    )

    print("Month found.")
    print(
        "Month title rect:",
        month_title.rect
    )
    print(
        "Month container rect:",
        month_container.rect
    )

    return month_container


def calculate_day_position(
    target_date,
    rect
):
    """
    CIRCUL calendar:
        Sunday -> Saturday

    Python weekday:
        Monday = 0
        Sunday = 6
    """

    first_day = target_date.replace(
        day=1
    )

    first_weekday = (
        first_day.weekday() + 1
    ) % 7

    index = (
        first_weekday
        + target_date.day
        - 1
    )

    row = index // 7
    col = index % 7

    days_in_month = calendar.monthrange(
        target_date.year,
        target_date.month
    )[1]

    rows = (
        first_weekday
        + days_in_month
        + 6
    ) // 7

    cell_width = rect["width"] / 7
    cell_height = rect["height"] / rows

    x = (
        rect["x"]
        + (col + 0.5) * cell_width
    )

    y = (
        rect["y"]
        + (row + 0.5) * cell_height
    )

    print("\nCalendar calculation")
    print("--------------------")
    print("Target date:", target_date)
    print("First weekday:", first_weekday)
    print("Row:", row)
    print("Column:", col)
    print("Calendar rows:", rows)
    print(
        "Click position:",
        int(x),
        int(y)
    )

    return int(x), int(y)


def wait_for_selected_date(
    driver,
    wait,
    target_date
):
    expected_text = target_date.strftime(
        "%b %d"
    )

    xpath = (
        '//android.view.ViewGroup['
        './/android.widget.TextView'
        '[@resource-id="'
        'com.circul.zg29:id/tab_sleep_text"'
        f' and @text="{expected_text}"]'
        ' and '
        './/android.widget.ImageView'
        '[@resource-id="'
        'com.circul.zg29:id/tab_sleep_img"]'
        ']'
    )

    wait.until(
        EC.presence_of_element_located(
            (
                AppiumBy.XPATH,
                xpath
            )
        )
    )

    print(
        f"Verified selected date: "
        f"{expected_text}"
    )


def select_date(
    driver,
    wait,
    target_date
):
    month_container = (
        find_month_container(
            driver,
            wait,
            target_date
        )
    )

    rect = month_container.rect

    # --------------------------------------------------------
    # Verify that the whole month is visible.
    # --------------------------------------------------------

    first_day = target_date.replace(
        day=1
    )

    first_weekday = (
        first_day.weekday() + 1
    ) % 7

    days_in_month = calendar.monthrange(
        target_date.year,
        target_date.month
    )[1]

    expected_rows = (
        first_weekday
        + days_in_month
        + 6
    ) // 7

    # Current Pixel 7 emulator:
    # one calendar row is approximately 144 px.
    expected_height = (
        expected_rows * 144
    )

    print(
        f"Expected calendar rows: "
        f"{expected_rows}"
    )

    print(
        f"Expected full month height: "
        f"{expected_height}px"
    )

    print(
        f"Actual visible month height: "
        f"{rect['height']}px"
    )

    if (
        rect["height"]
        < expected_height - 20
    ):
        raise RuntimeError(
            "Target month appears partially "
            "off-screen. "
            f"Expected about {expected_height}px "
            f"for {expected_rows} rows, "
            f"but only {rect['height']}px "
            f"is visible."
        )

    x, y = calculate_day_position(
        target_date,
        rect
    )

    print(
        f"\nClicking date "
        f"{target_date.isoformat()}..."
    )

    driver.execute_script(
        "mobile: clickGesture",
        {
            "x": x,
            "y": y
        }
    )

    time.sleep(2)

    wait_for_selected_date(
        driver,
        wait,
        target_date
    )

    time.sleep(1)

    print(
        f"Target date selected: "
        f"{target_date.isoformat()}"
    )


# ============================================================
# Daily Flow Helpers
# ============================================================

def get_daily_flow_items(driver):
    return driver.find_elements(
        AppiumBy.XPATH,
        '//*[@resource-id="'
        'com.circul.zg29:id/'
        'daily_flow_child_rv"]'
        '/*[@clickable="true"]'
    )


def wait_for_daily_flow(driver, timeout=10):
    WebDriverWait(
        driver,
        timeout
    ).until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "daily_flow_child_rv"
            )
        )
    )


# ============================================================
# BP Forecast Extraction
# ============================================================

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


# ============================================================
# Sleep Summary Extraction
# Nap + Sleep tracking + Sleep Apnea
# ============================================================

def get_sleep_card_title(item):
    """
    Return one of the supported Daily Flow sleep card titles.

    Primary path:
        daily_flow_sleep_title resource-id

    Fallback:
        inspect TextViews inside the clickable card. This makes
        Sleep Apnea discovery more robust if the app uses a
        slightly different card layout.
    """

    title_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_title"
    )

    if title_elements:
        title = (
            title_elements[0]
            .text
            .strip()
        )

        if title.lower() in {
            "nap",
            "sleep tracking",
            "sleep apnea"
        }:
            return title

    text_elements = item.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.TextView"
    )

    for element in text_elements:
        text = element.text.strip()

        if text.lower() in {
            "nap",
            "sleep tracking",
            "sleep apnea"
        }:
            return text

    return None


def get_sleep_card_time(item):
    time_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_time"
    )

    if time_elements:
        return (
            time_elements[0]
            .text
            .strip()
        )

    # Conservative fallback: look for a standalone HH:MM value.
    text_elements = item.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.TextView"
    )

    for element in text_elements:
        text = element.text.strip()

        if re.fullmatch(
            r"\d{1,2}:\d{2}",
            text
        ):
            return text

    return ""


def get_sleep_card_duration(item):
    duration_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_duration"
    )

    if duration_elements:
        return (
            duration_elements[0]
            .text
            .strip()
        )

    return ""


def make_empty_sleep_detail_fields():
    """
    Shared field set for both normal Sleep tracking and the
    conditional Sleep Apnea detail page.
    """

    return {
        # Top summary / template basics
        "sdnn":
            None,

        "odi":
            None,

        "summary_avg_hr":
            None,

        "avg_spo2":
            None,

        # Existing indicators kept internally
        "skin_temp_change":
            None,

        "sleep_recovery":
            None,

        "sdnn_change":
            None,

        # Sleep Debt / time ranges
        "sleep_duration_time":
            None,

        # The current inspected Android hierarchy does not expose
        # a reliable structured value for "Still Needed Time".
        "still_needed_time":
            None,

        "sleep_apnea_time_range":
            None,

        "nap_time_range":
            None,

        # Sleep stages
        "time_asleep":
            None,

        "sleep_period":
            None,

        "tracking_time":
            None,

        "awake_duration":
            None,

        "awake_percent":
            None,

        "rem_duration":
            None,

        "rem_percent":
            None,

        "light_duration":
            None,

        "light_percent":
            None,

        "deep_duration":
            None,

        "deep_percent":
            None,

        # SpO2 Trend
        "spo2_lt95_time":
            None,

        "spo2_lt90_time":
            None,

        "spo2_lt85_time":
            None,

        "spo2_lt80_time":
            None,

        "spo2_lt70_time":
            None,

        "spo2_lt60_time":
            None,

        "spo2_lt95_percent":
            None,

        "spo2_lt90_percent":
            None,

        "spo2_lt85_percent":
            None,

        "spo2_lt80_percent":
            None,

        "spo2_lt70_percent":
            None,

        "spo2_lt60_percent":
            None,

        "spo2_below_90_total_duration":
            None,

        # ODI Event Statistics
        "odi_lt95_frequency":
            None,

        "odi_lt90_frequency":
            None,

        "odi_lt85_frequency":
            None,

        "odi_lt80_frequency":
            None,

        "odi_lt70_frequency":
            None,

        "odi_lt60_frequency":
            None,

        "odi_lt95_percent":
            None,

        "odi_lt90_percent":
            None,

        "odi_lt85_percent":
            None,

        "odi_lt80_percent":
            None,

        "odi_lt70_percent":
            None,

        "odi_lt60_percent":
            None,

        "apnea_counts":
            None,

        # Heart rate
        "hr_avg":
            None,

        "hr_max":
            None,

        "hr_lowest":
            None,

        # Respiratory rate
        "resp_avg":
            None,

        "resp_max":
            None,

        "resp_lowest":
            None,

        # Sleep skin temperature
        "skin_temp_avg":
            None,

        "skin_temp_max":
            None,

        "skin_temp_lowest":
            None,

        "skin_temp_unit":
            None,

        "detail_status":
            None
    }


def extract_visible_sleep_records(
    driver,
    target_date
):
    """
    Discover visible sleep-related Daily Flow cards.

    Supported types:
        Nap
        Sleep tracking
        Sleep Apnea

    Nap remains summary-only.

    Sleep tracking and Sleep Apnea both open
    Detail Sleep Information and are enriched later.
    """

    records = []

    items = get_daily_flow_items(
        driver
    )

    for item in items:
        title = get_sleep_card_title(
            item
        )

        if title is None:
            continue

        try:
            time_text = get_sleep_card_time(
                item
            )

            duration_text = (
                get_sleep_card_duration(
                    item
                )
            )

            record = {
                "date":
                    target_date.isoformat(),

                "time":
                    time_text,

                "type":
                    title,

                "duration":
                    duration_text
            }

            record.update(
                make_empty_sleep_detail_fields()
            )

            if (
                title.lower()
                in {
                    "sleep tracking",
                    "sleep apnea"
                }
            ):
                record[
                    "detail_status"
                ] = "Pending"

            else:
                record[
                    "detail_status"
                ] = "Summary only"

            records.append(
                record
            )

            print(
                f"Sleep item found: "
                f"{time_text or '(no time)'} | "
                f"{title} | "
                f"Duration={duration_text or '(not exposed)'}"
            )

        except Exception as error:
            print(
                f"Could not parse "
                f"{title} summary:",
                error
            )

    return records

# ============================================================
# Sleep Detail Helpers
# ============================================================

def get_optional_text_by_id(
    driver,
    resource_id
):
    """
    Return the first non-empty text value for a resource-id.
    """

    elements = driver.find_elements(
        AppiumBy.ID,
        resource_id
    )

    for element in elements:
        text = element.text.strip()

        if text:
            return text

    return None


def parse_duration_percent(text):
    """
    Example:
        2h15min (24%)

    Return:
        ("2h15min", 24)
    """

    if not text:
        return None, None

    match = re.match(
        r"(.+?)\s*\((\d+)%\)",
        text
    )

    if not match:
        return text, None

    return (
        match.group(1).strip(),
        int(match.group(2))
    )


def parse_sleep_period_text(text):
    """
    Example:
        Sleep period is 6h27min,
        Tracking time is 9h22min.
    """

    if not text:
        return None, None

    match = re.search(
        r"Sleep period is\s*(.+?),\s*"
        r"Tracking time is\s*(.+?)\.?$",
        text
    )

    if not match:
        return None, None

    return (
        match.group(1).strip(),
        match.group(2).strip()
    )



def parse_first_number(text):
    """
    Extract the first numeric value from mixed UI text.

    Examples:
        "49.7ms" -> 49.7
        "62bpm"  -> 62
        "95%"    -> 95
        "54times" -> 54
    """

    if not text:
        return None

    match = re.search(
        r"-?\d+(?:\.\d+)?",
        text
    )

    if not match:
        return None

    number_text = match.group(0)

    if "." in number_text:
        return float(
            number_text
        )

    return int(
        number_text
    )


def collect_sleep_time_ranges(
    driver,
    detail
):
    """
    The detail page uses sleep_child_nap_rv for time-range cards.
    Each entry exposes:
        nap_time
        nap_text_type

    The type may be "Sleep Apnea" or "Nap".
    """

    containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "sleep_child_nap_rv"
    )

    if not containers:
        return

    apnea_ranges = []
    nap_ranges = []

    for container in containers:
        items = container.find_elements(
            AppiumBy.XPATH,
            "./*"
        )

        # Normal case: each recycler child contains one pair.
        for item in items:
            time_elements = item.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "nap_time"
            )

            type_elements = item.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "nap_text_type"
            )

            if (
                not time_elements
                or not type_elements
            ):
                continue

            time_range = (
                time_elements[0]
                .text
                .strip()
            )

            record_type = (
                type_elements[0]
                .text
                .strip()
                .lower()
            )

            if (
                record_type
                == "sleep apnea"
                and time_range
            ):
                apnea_ranges.append(
                    time_range
                )

            elif (
                record_type
                == "nap"
                and time_range
            ):
                nap_ranges.append(
                    time_range
                )

        # Fallback for a flatter hierarchy.
        if (
            not apnea_ranges
            and not nap_ranges
        ):
            time_elements = (
                container.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "nap_time"
                )
            )

            type_elements = (
                container.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "nap_text_type"
                )
            )

            for (
                time_element,
                type_element
            ) in zip(
                time_elements,
                type_elements
            ):
                time_range = (
                    time_element
                    .text
                    .strip()
                )

                record_type = (
                    type_element
                    .text
                    .strip()
                    .lower()
                )

                if (
                    record_type
                    == "sleep apnea"
                    and time_range
                ):
                    apnea_ranges.append(
                        time_range
                    )

                elif (
                    record_type
                    == "nap"
                    and time_range
                ):
                    nap_ranges.append(
                        time_range
                    )

    if apnea_ranges:
        detail[
            "sleep_apnea_time_range"
        ] = "; ".join(
            dict.fromkeys(
                apnea_ranges
            )
        )

    if nap_ranges:
        detail[
            "nap_time_range"
        ] = "; ".join(
            dict.fromkeys(
                nap_ranges
            )
        )


def _parse_current_android_hierarchy(driver):
    """
    Parse the current Appium page source with ElementTree.

    Why this exists:
    Appium element.find_elements() can sometimes return only
    part of a compound legend when some child rows are clipped
    or virtualized. The raw page-source XML contains the rows
    that Android exposes for the current viewport, so parsing
    the hierarchy directly is more reliable for the SpO2 Trend
    and ODI Event Statistics legends.
    """

    try:
        return ET.fromstring(
            driver.page_source
        )
    except Exception as error:
        print(
            "WARNING: Could not parse current "
            "Android page source:",
            error
        )
        return None


def _find_xml_nodes_by_resource_id(
    root,
    resource_id
):
    if root is None:
        return []

    return [
        node
        for node in root.iter()
        if node.attrib.get(
            "resource-id"
        ) == resource_id
    ]


def _xml_text_values(node):
    """
    Return non-empty text attributes from TextView descendants
    in hierarchy order.
    """

    values = []

    for child in node.iter():

        if (
            child.tag
            != "android.widget.TextView"
        ):
            continue

        value = (
            child.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            values.append(
                value
            )

    return values


def collect_spo2_trend_values(
    driver,
    detail
):
    """
    Parse every structured row exposed under SpO2 Trend.

    Example XML row:
        <95% | 7h48min | 70.3%

    Thresholds supported by the requested template:
        <95, <90, <85, <80, <70, <60

    Important:
    The CIRCUL app may omit conditional rows that do not apply.
    Such rows remain None/blank rather than being invented as 0.
    """

    root = (
        _parse_current_android_hierarchy(
            driver
        )
    )

    legend_id = (
        "com.circul.zg29:id/"
        "ll_spo2_duration_legend"
    )

    containers = (
        _find_xml_nodes_by_resource_id(
            root,
            legend_id
        )
    )

    for container in containers:

        # Each direct child is one threshold row.
        for row in list(
            container
        ):

            values = (
                _xml_text_values(
                    row
                )
            )

            if len(values) < 3:
                continue

            threshold_match = re.search(
                r"<\s*(95|90|85|80|70|60)\s*%",
                values[0]
            )

            if not threshold_match:
                continue

            threshold = (
                threshold_match
                .group(1)
            )

            time_value = (
                values[1]
                .strip()
            )

            percent_value = (
                parse_first_number(
                    values[2]
                )
            )

            if time_value:
                detail[
                    f"spo2_lt{threshold}_time"
                ] = time_value

            if (
                percent_value
                is not None
            ):
                detail[
                    f"spo2_lt{threshold}_percent"
                ] = percent_value

    # --------------------------------------------------------
    # Total duration below 90%
    # --------------------------------------------------------

    total_duration = None

    total_id = (
        "com.circul.zg29:id/"
        "sleep_odi_o2_all_time"
    )

    total_nodes = (
        _find_xml_nodes_by_resource_id(
            root,
            total_id
        )
    )

    for node in total_nodes:
        value = (
            node.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            total_duration = value
            break

    # Fallback to Appium ID lookup in case the XML parser
    # did not see the node in this viewport.
    if not total_duration:
        total_duration = (
            get_optional_text_by_id(
                driver,
                total_id
            )
        )

    if total_duration:

        detail[
            "spo2_below_90_total_duration"
        ] = total_duration

        # The template has both "<90% Time" and the explicitly
        # labeled "Total duration of blood oxygen less than 90%".
        # When the <90% legend row is not exposed reliably but
        # the explicit total-duration value is exposed, use that
        # equivalent duration as a safe fallback.
        if (
            detail.get(
                "spo2_lt90_time"
            )
            is None
        ):
            detail[
                "spo2_lt90_time"
            ] = total_duration


def collect_odi_event_values(
    driver,
    detail
):
    """
    Parse every structured ODI Event Statistics row.

    Example XML row:
        SpO2 <95% | Frequency 70 | 45.75%

    Thresholds supported:
        <95, <90, <85, <80, <70, <60

    Rows not exposed by CIRCUL remain blank.
    """

    root = (
        _parse_current_android_hierarchy(
            driver
        )
    )

    legend_id = (
        "com.circul.zg29:id/"
        "ll_odi_event_legend"
    )

    containers = (
        _find_xml_nodes_by_resource_id(
            root,
            legend_id
        )
    )

    for container in containers:

        for row in list(
            container
        ):

            values = (
                _xml_text_values(
                    row
                )
            )

            if len(values) < 3:
                continue

            threshold_match = re.search(
                r"<\s*(95|90|85|80|70|60)\s*%",
                values[0]
            )

            if not threshold_match:
                continue

            threshold = (
                threshold_match
                .group(1)
            )

            frequency = (
                parse_first_number(
                    values[1]
                )
            )

            percent = (
                parse_first_number(
                    values[2]
                )
            )

            if (
                frequency
                is not None
            ):
                detail[
                    f"odi_lt{threshold}_frequency"
                ] = frequency

            if percent is not None:
                detail[
                    f"odi_lt{threshold}_percent"
                ] = percent

    # --------------------------------------------------------
    # Apnea counts
    # --------------------------------------------------------

    apnea_count = None

    apnea_id = (
        "com.circul.zg29:id/"
        "sleep_odi_apnea_count"
    )

    apnea_nodes = (
        _find_xml_nodes_by_resource_id(
            root,
            apnea_id
        )
    )

    for node in apnea_nodes:
        value = (
            node.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            apnea_count = (
                parse_first_number(
                    value
                )
            )
            break

    if apnea_count is None:

        apnea_count_text = (
            get_optional_text_by_id(
                driver,
                apnea_id
            )
        )

        if apnea_count_text:
            apnea_count = (
                parse_first_number(
                    apnea_count_text
                )
            )

    if apnea_count is not None:
        detail[
            "apnea_counts"
        ] = apnea_count



def collect_sleep_debt_values(
    driver,
    detail
):
    """
    Structured value currently exposed under the Sleep Debt
    recommendation section.

    The inspected hierarchy exposes "Sleep duration" through
    insight_sleep_duration.

    "Still Needed Time" appears in the requested spreadsheet
    template, but the inspected custom sleep_child_track view
    does not expose a reliable text value, so it remains blank.
    """

    sleep_duration = (
        get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            "insight_sleep_duration"
        )
    )

    if sleep_duration:
        detail[
            "sleep_duration_time"
        ] = sleep_duration


def collect_norm_indicator_values(
    driver,
    detail
):
    """
    Collect structured indicator cards such as:

        Skin Temperature -> -6.8°F
        Sleep recovery    -> 94.9
        SDNN              -> +17.5ms

    These items share the same title/value resource IDs.
    """

    containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "sleep_child_norm_rv"
    )

    if not containers:
        return

    container = containers[0]

    items = container.find_elements(
        AppiumBy.XPATH,
        './*'
    )

    for item in items:
        title_elements = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "item_norm_title_text"
        )

        value_elements = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "item_norm_title_value"
        )

        if (
            not title_elements
            or not value_elements
        ):
            continue

        title = (
            title_elements[0]
            .text
            .strip()
            .lower()
        )

        value = (
            value_elements[0]
            .text
            .strip()
        )

        if not value:
            continue

        if title == "skin temperature":
            detail[
                "skin_temp_change"
            ] = value

        elif title == "sleep recovery":
            detail[
                "sleep_recovery"
            ] = value

        elif title == "sdnn":
            detail[
                "sdnn_change"
            ] = value


def collect_sleep_stage_values(
    driver,
    detail
):
    stage_containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "state_detail"
    )

    if not stage_containers:
        return

    container = stage_containers[0]

    titles = container.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "tv_title"
    )

    messages = container.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "tv_message"
    )

    for (
        title_element,
        message_element
    ) in zip(
        titles,
        messages
    ):
        title = (
            title_element
            .text
            .strip()
            .replace(":", "")
            .lower()
        )

        message = (
            message_element
            .text
            .strip()
        )

        (
            duration,
            percent
        ) = parse_duration_percent(
            message
        )

        if title == "awake":
            detail[
                "awake_duration"
            ] = duration

            detail[
                "awake_percent"
            ] = percent

        elif title == "rem":
            detail[
                "rem_duration"
            ] = duration

            detail[
                "rem_percent"
            ] = percent

        elif title == "light":
            detail[
                "light_duration"
            ] = duration

            detail[
                "light_percent"
            ] = percent

        elif title == "deep":
            detail[
                "deep_duration"
            ] = duration

            detail[
                "deep_percent"
            ] = percent


def collect_current_sleep_detail_view(
    driver,
    detail
):
    """
    Collect any Sleep tracking / Sleep Apnea detail fields
    currently present in the Android UI hierarchy.
    """

    # --------------------------------------------------------
    # Top summary: normal Sleep tracking
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_dial_left_hrv_sdnn"
    )

    if value:
        detail["sdnn"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_dial_left_avg_hr"
    )

    if value:
        detail[
            "summary_avg_hr"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Top summary: conditional Sleep Apnea page
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_left_hrv_sdnn"
    )

    if value:
        detail["sdnn"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_left_avg_hr"
    )

    if value:
        detail[
            "summary_avg_hr"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_right_odi"
    )

    if value:
        detail[
            "odi"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_right_avg_o2"
    )

    if value:
        detail[
            "avg_spo2"
        ] = parse_first_number(
            value
        )

    # Fallback: Blood oxygen statistics also exposes Avg SpO2.
    if (
        detail.get(
            "avg_spo2"
        )
        is None
    ):
        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            "tv_spo2_avg"
        )

        if value:
            detail[
                "avg_spo2"
            ] = parse_first_number(
                value
            )

    # --------------------------------------------------------
    # Indicator cards
    # --------------------------------------------------------

    collect_norm_indicator_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Sleep Debt / session ranges
    # --------------------------------------------------------

    collect_sleep_debt_values(
        driver,
        detail
    )

    collect_sleep_time_ranges(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Sleep stages summary
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_child_stages_eff_time"
    )

    if value:
        detail[
            "time_asleep"
        ] = value

    period_text = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_child_stages_two_time"
    )

    if period_text:
        (
            sleep_period,
            tracking_time
        ) = parse_sleep_period_text(
            period_text
        )

        if sleep_period:
            detail[
                "sleep_period"
            ] = sleep_period

        if tracking_time:
            detail[
                "tracking_time"
            ] = tracking_time

    # --------------------------------------------------------
    # Awake / REM / Light / Deep
    # --------------------------------------------------------

    collect_sleep_stage_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Conditional SpO2 / ODI sections
    # --------------------------------------------------------

    collect_spo2_trend_values(
        driver,
        detail
    )

    collect_odi_event_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Heart Rate
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_ave"
    )

    if value:
        detail["hr_avg"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_max"
    )

    if value:
        detail["hr_max"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_min"
    )

    if value:
        detail[
            "hr_lowest"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Respiratory Rate
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_ave"
    )

    if value:
        detail["resp_avg"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_max"
    )

    if value:
        detail["resp_max"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_min"
    )

    if value:
        detail[
            "resp_lowest"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Sleep Skin Temperature
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_avg"
    )

    if value:
        detail[
            "skin_temp_avg"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_max"
    )

    if value:
        detail[
            "skin_temp_max"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_min"
    )

    if value:
        detail[
            "skin_temp_lowest"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_avg_unit"
    )

    if value:
        detail[
            "skin_temp_unit"
        ] = value

# ============================================================
# Formal Sleep Detail Extraction
# ============================================================

def extract_sleep_detail(driver):
    """
    Extract structured data from either:
        - normal Sleep tracking detail
        - conditional Sleep Apnea detail

    The same Detail Sleep Information page and sleep_nested
    ScrollView are used, but Sleep Apnea exposes additional
    SpO2/ODI fields.
    """

    detail = make_empty_sleep_detail_fields()

    detail[
        "detail_status"
    ] = "Extracted"

    # Sleep Apnea detail is longer than normal Sleep tracking.
    max_scrolls = 20

    for scroll_number in range(
        max_scrolls
    ):
        collect_current_sleep_detail_view(
            driver,
            detail
        )

        scroll_views = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "sleep_nested"
        )

        if not scroll_views:
            detail[
                "detail_status"
            ] = (
                "Detail scroll view not found"
            )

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
                        0.30
                }
            )
        )

        time.sleep(0.6)

        after = driver.page_source

        if after == before:
            break

        print(
            f"Sleep detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        # The last successful movement can return False.
        # Continue so the final viewport is collected.
        if not can_scroll_more:
            continue

    collect_current_sleep_detail_view(
        driver,
        detail
    )

    print("\nSleep detail extracted:")

    for key, value in detail.items():
        print(
            f"  {key}: {value}"
        )

    return detail

# ============================================================
# Find a Specific Sleep Card Again
# ============================================================

def find_sleep_card(
    driver,
    record
):
    """
    Re-find a Daily Flow sleep card after returning from detail.

    Matching priority:
        Type
        Time when available
        Duration when available
    """

    items = get_daily_flow_items(
        driver
    )

    for item in items:
        title_text = get_sleep_card_title(
            item
        )

        if title_text is None:
            continue

        if (
            title_text.lower()
            != record["type"].lower()
        ):
            continue

        time_text = get_sleep_card_time(
            item
        )

        duration_text = (
            get_sleep_card_duration(
                item
            )
        )

        if (
            record.get("time")
            and time_text
            and time_text
            != record["time"]
        ):
            continue

        if (
            record.get("duration")
            and duration_text
            and duration_text
            != record["duration"]
        ):
            continue

        return item

    return None


# ============================================================
# Open One Sleep Detail + Extract + Back
# ============================================================

def extract_detail_for_sleep_record(
    driver,
    target_date,
    record
):
    """
    Sleep tracking and Sleep Apnea both open
    Detail Sleep Information.

    Nap remains summary-only.
    """

    record_type = (
        record["type"]
        .lower()
    )

    if record_type not in {
        "sleep tracking",
        "sleep apnea"
    }:
        record[
            "detail_status"
        ] = "Summary only"

        return record

    print(
        f"\nOpening "
        f"{record['type']} detail: "
        f"{record.get('time') or '(no time)'}"
    )

    card = find_sleep_card(
        driver,
        record
    )

    if card is None:
        record[
            "detail_status"
        ] = "Daily Flow card not found"

        print(
            "WARNING: Could not re-find "
            f"{record['type']} card."
        )

        return record

    card.click()

    try:
        WebDriverWait(
            driver,
            10
        ).until(
            EC.presence_of_element_located(
                (
                    AppiumBy.ANDROID_UIAUTOMATOR,
                    'new UiSelector().text('
                    '"Detail Sleep Information")'
                )
            )
        )

    except Exception:
        print(
            "WARNING: Detail Sleep Information "
            "did not open."
        )

        record[
            "detail_status"
        ] = "Detail page not opened"

        if not driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_child_rv"
        ):
            driver.back()
            time.sleep(2)

        return record

    print(
        "Detail Sleep Information opened."
    )

    try:
        detail = extract_sleep_detail(
            driver
        )

        record.update(
            detail
        )

    except Exception as error:
        print(
            "ERROR while extracting "
            f"{record['type']} detail:",
            error
        )

        record[
            "detail_status"
        ] = (
            "Detail extraction failed: "
            f"{type(error).__name__}"
        )

        safe_time = (
            record.get(
                "time",
                "unknown"
            )
            .replace(":", "-")
        )

        safe_type = (
            record["type"]
            .replace(" ", "_")
        )

        try:
            driver.save_screenshot(
                f"debug_sleep_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}_"
                f"{safe_type}.png"
            )

            with open(
                f"debug_sleep_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}_"
                f"{safe_type}.xml",
                "w",
                encoding="utf-8"
            ) as file:
                file.write(
                    driver.page_source
                )

        except Exception:
            pass

    finally:
        driver.back()

        time.sleep(2)

        wait_for_daily_flow(
            driver,
            timeout=10
        )

        print(
            "Returned to Daily Flow."
        )

    return record


# ============================================================
# Enrich Visible Sleep Records
# ============================================================

def enrich_sleep_records_with_details(
    driver,
    target_date,
    records,
    detail_cache
):
    """
    Enrich Sleep tracking and Sleep Apnea records.

    Nap remains summary-only.

    detail_cache prevents duplicate openings when Daily Flow
    viewports overlap during scrolling.
    """

    enriched = []

    for record in records:
        key = (
            record["date"],
            record.get("time"),
            record["type"],
            record.get("duration")
        )

        if (
            record["type"].lower()
            == "nap"
        ):
            record[
                "detail_status"
            ] = "Summary only"

            enriched.append(
                record
            )

            continue

        if key in detail_cache:
            record.update(
                detail_cache[key]
            )

            enriched.append(
                record
            )

            continue

        record = extract_detail_for_sleep_record(
            driver,
            target_date,
            record
        )

        if (
            record.get(
                "detail_status"
            )
            == "Extracted"
        ):
            detail_cache[key] = {
                field: value
                for field, value
                in record.items()
                if field not in {
                    "date",
                    "time",
                    "type",
                    "duration"
                }
            }

        enriched.append(
            record
        )

    return enriched

# ============================================================
# Daily Flow Screen Signature
# ============================================================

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


# ============================================================
# Scroll Daily Flow
# ============================================================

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


# ============================================================
# Extract All Target Records for One Date
# ============================================================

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


# ============================================================
# Batch Deduplication
# ============================================================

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


# ============================================================
# Counts
# ============================================================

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


# ============================================================
# Terminal Output
# ============================================================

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

# ============================================================
# HRV Home / Detail Navigation
# ============================================================

def open_home(driver):
    """
    Return to the CIRCUL Home tab after the Daily Flow phase.
    """

    home_tab_id = (
        "com.circul.zg29:id/"
        "tab_main_linear"
    )

    max_back_attempts = 5

    for attempt in range(
        max_back_attempts + 1
    ):
        home_tabs = driver.find_elements(
            AppiumBy.ID,
            home_tab_id
        )

        if home_tabs:
            home_tabs[0].click()

            WebDriverWait(
                driver,
                10
            ).until(
                EC.presence_of_element_located(
                    (
                        AppiumBy.ID,
                        "com.circul.zg29:id/"
                        "home_name"
                    )
                )
            )

            print("Home opened.")

            time.sleep(2)

            return

        if attempt < max_back_attempts:
            driver.back()
            time.sleep(1)

    raise RuntimeError(
        "Could not navigate to Home."
    )


def open_hrv_detail(driver):
    """
    Open the HRV card from Home.

    Important:
    Do not use generic UiScrollable(scrollable(true)).
    CIRCUL contains multiple scrollable containers and ViewPagers,
    which can accidentally switch to Insight / Daily Flow.

    This version uses only a bounded vertical Home scroll gesture.
    """

    print(
        "\nOpening HRV module from Home..."
    )

    home_name_id = (
        "com.circul.zg29:id/"
        "home_name"
    )

    # --------------------------------------------------------
    # Make sure we are really on Home.
    # --------------------------------------------------------

    if not driver.find_elements(
            AppiumBy.ID,
            home_name_id
    ):
        open_home(
            driver
        )

    time.sleep(1)

    def find_hrv_card():
        # Primary locator.
        cards = driver.find_elements(
            AppiumBy.XPATH,
            '//*[@resource-id="'
            'com.circul.zg29:id/'
            'over_hrv_sdnn_diff"]'
            '/ancestor::*'
            '[@clickable="true"][1]'
        )

        if cards:
            return cards

        # Fallback by visible title.
        cards = driver.find_elements(
            AppiumBy.XPATH,
            '//*[@text="HRV"]'
            '/ancestor::*'
            '[@clickable="true"][1]'
        )

        return cards

    # --------------------------------------------------------
    # First check current Home viewport.
    # --------------------------------------------------------

    cards = find_hrv_card()

    # --------------------------------------------------------
    # Reset Home toward the top.
    #
    # IMPORTANT:
    # This gesture stays inside the center content region.
    # It does NOT touch the bottom navigation or use a generic
    # UiScrollable.
    # --------------------------------------------------------

    if not cards:

        print(
            "HRV not visible. "
            "Resetting Home toward top..."
        )

        for _ in range(6):

            # Verify Home before every gesture.
            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                open_home(
                    driver
                )

            try:
                can_scroll_more = (
                    driver.execute_script(
                        "mobile: scrollGesture",
                        {
                            "left": 120,
                            "top": 360,
                            "width": 840,
                            "height": 1550,
                            "direction": "up",
                            "percent": 0.70
                        }
                    )
                )

            except Exception:
                break

            time.sleep(0.45)

            if not can_scroll_more:
                break

        cards = find_hrv_card()

    # --------------------------------------------------------
    # Search downward through Home.
    # --------------------------------------------------------

    if not cards:

        for scroll_number in range(
                10
        ):
            print(
                f"HRV not visible. "
                f"Scrolling Home down "
                f"{scroll_number + 1}..."
            )

            # If anything somehow changed the tab,
            # immediately restore Home instead of continuing.
            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                print(
                    "WARNING: Left Home during HRV search. "
                    "Restoring Home..."
                )

                open_home(
                    driver
                )

                time.sleep(0.8)

            try:
                can_scroll_more = (
                    driver.execute_script(
                        "mobile: scrollGesture",
                        {
                            "left": 120,
                            "top": 360,
                            "width": 840,
                            "height": 1550,
                            "direction": "down",
                            "percent": 0.58
                        }
                    )
                )

            except Exception as error:
                print(
                    "Home vertical scroll failed:",
                    type(error).__name__,
                    error
                )

                break

            time.sleep(0.6)

            # Verify we are still on Home.
            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                print(
                    "WARNING: Home was lost after "
                    "vertical scroll. Restoring..."
                )

                open_home(
                    driver
                )

                time.sleep(0.8)

            cards = find_hrv_card()

            if cards:
                print(
                    "HRV card found."
                )
                break

            if not can_scroll_more:
                print(
                    "Home bottom reached while "
                    "searching for HRV."
                )
                break

    if not cards:
        raise RuntimeError(
            "Could not locate the HRV card on Home."
        )

    # --------------------------------------------------------
    # Click HRV card.
    # --------------------------------------------------------

    try:
        cards[0].click()

    except Exception:
        rect = cards[0].rect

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

    # --------------------------------------------------------
    # Verify detail page.
    # --------------------------------------------------------

    WebDriverWait(
        driver,
        10
    ).until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "bar_start_text"
            )
        )
    )

    title = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "bar_start_text"
    )

    if (
            title
            != "Detail HRV Information"
    ):
        raise RuntimeError(
            "HRV card was clicked, but "
            "Detail HRV Information did not open."
        )

    print(
        "Detail HRV Information opened."
    )

    time.sleep(2)


def return_to_home_from_hrv(driver):
    """
    Return from Detail HRV Information to Home.
    """

    back_buttons = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/bar_back"
    )

    if back_buttons:
        back_buttons[0].click()
    else:
        driver.back()

    WebDriverWait(
        driver,
        10
    ).until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "home_name"
            )
        )
    )

    print(
        "Returned to Home from HRV."
    )

    time.sleep(1)


# ============================================================
# HRV Extraction Helpers
# ============================================================

def empty_hrv_record(
    target_date,
    status="No Data"
):
    return {
        "date":
            target_date.isoformat(),

        "analyze_heartbeat_count":
            None,

        "average_heart_rate":
            None,

        "maximum_rr_interval":
            None,

        "slowest_heart_rate":
            None,

        "fastest_heart_rate":
            None,

        "sdnn":
            None,

        "sdann":
            None,

        "rmssd":
            None,

        "nn50":
            None,

        "pnn50":
            None,

        "triangle_idx":
            None,

        "hfp":
            None,

        "lfp":
            None,

        "lf_hf":
            None,

        "status":
            status
    }


def parse_number_if_possible(value):
    """
    Convert simple numeric text to int/float for cleaner Excel.

    Examples:
        "5212"   -> 5212
        "47.6"   -> 47.6
        None     -> None
    """

    if value is None:
        return None

    value = value.strip()

    if not value:
        return None

    if re.fullmatch(
        r"-?\d+",
        value
    ):
        return int(value)

    if re.fullmatch(
        r"-?\d+\.\d+",
        value
    ):
        return float(value)

    return value


def collect_current_hrv_view(
    driver,
    record
):
    """
    Collect any HRV values currently exposed in the
    Android hierarchy.
    """

    field_to_id = {
        "analyze_heartbeat_count":
            "tv_hrv_detail_ahb_count",

        "average_heart_rate":
            "tv_hrv_detail_ahr_count",

        "maximum_rr_interval":
            "tv_hrv_detail_mrri_count",

        "slowest_heart_rate":
            "tv_hrv_detail_shr_count",

        "fastest_heart_rate":
            "tv_hrv_detail_fhr_count",

        "sdnn":
            "tv_hrv_detail_sdnn",

        "sdann":
            "tv_hrv_detail_sdann",

        "rmssd":
            "tv_hrv_detail_rmssd",

        "nn50":
            "tv_hrv_detail_nn50",

        "pnn50":
            "tv_hrv_detail_pnn50",

        # The app resource-id contains this typo.
        "triangle_idx":
            "tv_hrv_detail_trangleidx",

        "hfp":
            "tv_hrv_detail_hfp",

        "lfp":
            "tv_hrv_detail_lfp",

        # The app calls this value vlfp internally,
        # while the UI label is LF/HF.
        "lf_hf":
            "tv_hrv_detail_vlfp"
    }

    for (
        field,
        short_id
    ) in field_to_id.items():
        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            + short_id
        )

        if value is not None:
            record[
                field
            ] = parse_number_if_possible(
                value
            )


def scroll_hrv_to_top(driver):
    """
    Reset the HRV ScrollView to the top before reading a date.
    """

    max_attempts = 10

    for _ in range(
        max_attempts
    ):
        scroll_views = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "sleep_hrv_nested"
        )

        if not scroll_views:
            return

        scroll_view = scroll_views[0]

        before = driver.page_source

        driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId":
                    scroll_view.id,

                "direction":
                    "up",

                "percent":
                    0.80
            }
        )

        time.sleep(0.35)

        after = driver.page_source

        if after == before:
            break


def extract_hrv_current_date(
    driver,
    target_date
):
    """
    Extract all structured HRV values for the currently
    selected HRV date.
    """

    print(
        f"\nExtracting HRV data for "
        f"{target_date.isoformat()}..."
    )

    record = empty_hrv_record(
        target_date,
        status="Pending"
    )

    scroll_hrv_to_top(
        driver
    )

    max_scrolls = 10

    for scroll_number in range(
        max_scrolls
    ):
        collect_current_hrv_view(
            driver,
            record
        )

        scroll_views = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "sleep_hrv_nested"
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
                        0.50
                }
            )
        )

        time.sleep(0.45)

        after = driver.page_source

        if after == before:
            break

        print(
            f"HRV detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        # The final gesture may move while returning False.
        if not can_scroll_more:
            continue

    # Read the final viewport too.
    collect_current_hrv_view(
        driver,
        record
    )

    metric_fields = [
        "analyze_heartbeat_count",
        "average_heart_rate",
        "maximum_rr_interval",
        "slowest_heart_rate",
        "fastest_heart_rate",
        "sdnn",
        "sdann",
        "rmssd",
        "nn50",
        "pnn50",
        "triangle_idx",
        "hfp",
        "lfp",
        "lf_hf"
    ]

    found_count = sum(
        1
        for field in metric_fields
        if record.get(field) is not None
    )

    if found_count == len(
        metric_fields
    ):
        record[
            "status"
        ] = "Extracted"

    elif found_count > 0:
        record[
            "status"
        ] = "Partial"

    else:
        no_data_messages = driver.find_elements(
            AppiumBy.XPATH,
            '//*[contains('
            '@text,'
            '"No valid data"'
            ')]'
        )

        if no_data_messages:
            record[
                "status"
            ] = "No Data"
        else:
            record[
                "status"
            ] = "No Data"

    print(
        f"HRV status: "
        f"{record['status']}"
    )

    if record[
        "status"
    ] != "No Data":
        print(
            f"  Analyze heart beat count: "
            f"{record['analyze_heartbeat_count']}"
        )
        print(
            f"  Average heart rate: "
            f"{record['average_heart_rate']}"
        )
        print(
            f"  Maximum RR interval: "
            f"{record['maximum_rr_interval']}"
        )
        print(
            f"  Slowest heart rate: "
            f"{record['slowest_heart_rate']}"
        )
        print(
            f"  Fastest heart rate: "
            f"{record['fastest_heart_rate']}"
        )
        print(
            f"  SDNN: "
            f"{record['sdnn']}"
        )
        print(
            f"  SDANN: "
            f"{record['sdann']}"
        )
        print(
            f"  RMSSD: "
            f"{record['rmssd']}"
        )
        print(
            f"  NN50: "
            f"{record['nn50']}"
        )
        print(
            f"  PNN50: "
            f"{record['pnn50']}"
        )
        print(
            f"  TriangleIdx: "
            f"{record['triangle_idx']}"
        )
        print(
            f"  HFP: "
            f"{record['hfp']}"
        )
        print(
            f"  LFP: "
            f"{record['lfp']}"
        )
        print(
            f"  LF/HF: "
            f"{record['lf_hf']}"
        )

    return record


def extract_all_hrv_records(
    driver,
    wait
):
    """
    HRV phase.

    This runs AFTER the BP + Sleep Daily Flow workflow:
        Home
        -> HRV
        -> select each date
        -> extract HRV
        -> return Home
    """

    records = []

    print("\n")
    print("#" * 70)
    print(
        "STARTING HRV EXTRACTION PHASE"
    )
    print("#" * 70)

    open_home(
        driver
    )

    open_hrv_detail(
        driver
    )

    try:
        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n" + "=" * 60)

            print(
                f"PROCESSING HRV DATE: "
                f"{target_date.isoformat()}"
            )

            print("=" * 60)

            open_calendar(
                driver,
                wait
            )

            select_date(
                driver,
                wait,
                target_date
            )

            # Give the HRV detail values time to refresh.
            time.sleep(1.5)

            record = extract_hrv_current_date(
                driver,
                target_date
            )

            records.append(
                record
            )

    finally:
        # Return to Home even if one HRV date fails.
        try:
            return_to_home_from_hrv(
                driver
            )

        except Exception as error:
            print(
                "WARNING: Could not return "
                "to Home from HRV:",
                error
            )

    return records


def build_hrv_error_records(
    error
):
    """
    If the entire HRV phase fails, preserve BP/Sleep output
    and write one HRV error row per requested date.
    """

    records = []

    status = (
        "HRV phase failed: "
        f"{type(error).__name__}"
    )

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        records.append(
            empty_hrv_record(
                target_date,
                status=status
            )
        )

    return records



# ============================================================
# Activity Home / Detail Navigation + Extraction
# ============================================================

ACTIVITY_TEMPLATE_FIELDS = [
    "date",

    # Activity
    "activity_burn",
    "total_steps",
    "activity_time",

    # Activity Data
    "activity_data_total_steps",
    "activity_data_activity_burn",
    "walking_distance",
    "total_burn",
    "activity_data_activity_time",
    "average_heart_rate",

    # Activity Intensity
    "intensity_high",
    "intensity_low",
    "intensity_activity_time",

    # Steps
    "steps_max",
    "steps_lowest",
    "steps",

    # Heart Rate
    "heart_rate_average",
    "heart_rate_max",
    "heart_rate_lowest"
]


ACTIVITY_RESOURCE_IDS = {
    # Top Activity summary
    "activity_burn":
        "tv_operation_burn",

    "total_steps":
        "tv_operation_step",

    "activity_time":
        "tv_operation_time",

    # Activity Data
    "activity_data_total_steps":
        "tv_operation_progress_step_count",

    "activity_data_activity_burn":
        "tv_operation_progress_burn_count",

    "walking_distance":
        "tv_operation_progress_distance_count",

    "total_burn":
        "tv_operation_progress_total_burn_count",

    "activity_data_activity_time":
        "tv_operation_progress_time_count",

    "average_heart_rate":
        "tv_operation_progress_ahr_count",

    # Activity Intensity
    "intensity_high":
        "tv_operation_burn_cal",

    "intensity_low":
        "tv_operation_burn_time",

    "intensity_activity_time":
        "tv_operation_burn_step",

    # Steps
    "steps_max":
        "operation_tv_step_call",

    "steps_lowest":
        "operation_tv_step_time",

    "steps":
        "operation_tv_step_count",

    # Heart Rate
    "heart_rate_average":
        "tv_pr_ave",

    "heart_rate_max":
        "tv_pr_max",

    "heart_rate_lowest":
        "tv_pr_min"
}


# ============================================================
# Workout Summary + Detail
# ============================================================
# Workout summary rows live at the bottom of the Activity page.
# One Activity date can contain zero, one, or multiple workouts.

WORKOUT_SUMMARY_FIELDS = [
    "date",
    "workout_index",
    "type",
    "time_range",
    "workout_time",
    "activity_burn",
    "total_steps",
    "avg_hr"
]


WORKOUT_SUMMARY_RESOURCE_IDS = {
    "type":
        "operation_record_title",

    "time_range":
        "operation_record_tv_time",

    "workout_time":
        "operation_record_tv_min",

    "activity_burn":
        "operation_record_tv_cal",

    "total_steps":
        "operation_record_tv_step",

    "avg_hr":
        "operation_record_tv_bpm"
}


# Requested standalone Workout Detail worksheet.
# Cadence is intentionally retained as a blank field because the
# inspected CIRCUL hierarchy does not expose a reliable cadence value.
WORKOUT_DETAIL_FIELDS = [
    "date_time",
    "total_workout_time",
    "average_hr",
    "activity_burn",
    "max_hr",
    "steps",
    "cadence",
    "hr_avg",
    "hr_max",
    "hr_lowest",
    "steps_max",
    "steps_lowest",
    "steps_total",
    "intensity_high",
    "intensity_low",
    "intensity_activity"
]


WORKOUT_DETAIL_RESOURCE_IDS = {
    "date_time":
        "operation_title_user_birthday",

    "total_workout_time":
        "operation_title_time",

    "average_hr":
        "operation_record_detail_pr",

    "activity_burn":
        "operation_record_detail_burn",

    "max_hr":
        "operation_record_detail_max_pr",

    "steps":
        "operation_record_detail_distance",

    "hr_avg":
        "operation_record_detail_pr_ave",

    "hr_max":
        "operation_record_detail_pr_max",

    "hr_lowest":
        "operation_record_detail_pr_min",

    "steps_max":
        "operation_record_detail_chart_step_max",

    "steps_lowest":
        "operation_record_detail_chart_step_min",

    "steps_total":
        "operation_record_detail_chart_total_step",

    "intensity_high":
        "tv_operation_burn_cal",

    "intensity_low":
        "tv_operation_burn_time",

    "intensity_activity":
        "tv_operation_burn_step"
}



def empty_activity_record(
    target_date,
    status="No Data"
):
    record = {
        field: None
        for field in ACTIVITY_TEMPLATE_FIELDS
    }

    record[
        "date"
    ] = target_date.isoformat()

    record[
        "status"
    ] = status

    return record


def open_activity_detail(
        driver
):
    """
    Open Activity from Home.

    Uses bounded vertical Home scrolling only.

    Do not use generic UiScrollable(scrollable(true)),
    because CIRCUL contains multiple scrollable containers
    and ViewPagers.
    """

    print(
        "\nOpening Activity module from Home..."
    )

    home_name_id = (
        "com.circul.zg29:id/"
        "home_name"
    )

    # --------------------------------------------------------
    # Make sure we are really on Home.
    # --------------------------------------------------------

    if not driver.find_elements(
            AppiumBy.ID,
            home_name_id
    ):
        open_home(
            driver
        )

    time.sleep(1)

    def find_activity_card():

        cards = driver.find_elements(
            AppiumBy.XPATH,
            '//*[@text="Activity"]'
            '/ancestor::*'
            '[@clickable="true"][1]'
        )

        return cards

    # --------------------------------------------------------
    # Check current viewport first.
    # --------------------------------------------------------

    cards = find_activity_card()

    # --------------------------------------------------------
    # Reset Home toward top first.
    # --------------------------------------------------------

    if not cards:

        print(
            "Activity not visible. "
            "Resetting Home toward top..."
        )

        for _ in range(6):

            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                open_home(
                    driver
                )

            try:
                can_scroll_more = (
                    driver.execute_script(
                        "mobile: scrollGesture",
                        {
                            "left": 120,
                            "top": 360,
                            "width": 840,
                            "height": 1550,
                            "direction": "up",
                            "percent": 0.70
                        }
                    )
                )

            except Exception:
                break

            time.sleep(0.45)

            if not can_scroll_more:
                break

        cards = find_activity_card()

    # --------------------------------------------------------
    # Search downward through Home.
    # --------------------------------------------------------

    if not cards:

        for scroll_number in range(
                10
        ):
            print(
                f"Activity not visible. "
                f"Scrolling Home down "
                f"{scroll_number + 1}..."
            )

            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                print(
                    "WARNING: Left Home during "
                    "Activity search. Restoring Home..."
                )

                open_home(
                    driver
                )

                time.sleep(0.8)

            try:
                can_scroll_more = (
                    driver.execute_script(
                        "mobile: scrollGesture",
                        {
                            "left": 120,
                            "top": 360,
                            "width": 840,
                            "height": 1550,
                            "direction": "down",
                            "percent": 0.58
                        }
                    )
                )

            except Exception as error:
                print(
                    "Home vertical scroll failed:",
                    type(error).__name__,
                    error
                )

                break

            time.sleep(0.6)

            if not driver.find_elements(
                    AppiumBy.ID,
                    home_name_id
            ):
                print(
                    "WARNING: Home was lost after "
                    "vertical scroll. Restoring..."
                )

                open_home(
                    driver
                )

                time.sleep(0.8)

            cards = find_activity_card()

            if cards:
                print(
                    "Activity card found."
                )
                break

            if not can_scroll_more:
                print(
                    "Home bottom reached while "
                    "searching for Activity."
                )
                break

    if not cards:
        raise RuntimeError(
            "Could not locate the Activity card on Home."
        )

    # --------------------------------------------------------
    # Click Activity.
    # --------------------------------------------------------

    try:
        cards[0].click()

    except Exception:
        rect = cards[0].rect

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

    # --------------------------------------------------------
    # Verify Activity detail page.
    # --------------------------------------------------------

    WebDriverWait(
        driver,
        10
    ).until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "bar_start_text"
            )
        )
    )

    title = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "bar_start_text"
    )

    if title != "Activity":
        raise RuntimeError(
            "Activity card was clicked, but "
            "the Activity detail page did not open."
        )

    print(
        "Activity detail page opened."
    )

    time.sleep(2)


def return_to_home_from_activity(
    driver
):
    """
    Return from Activity to Home.
    """

    back_buttons = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/bar_back"
    )

    if back_buttons:
        back_buttons[0].click()

    else:
        driver.back()

    WebDriverWait(
        driver,
        10
    ).until(
        EC.presence_of_element_located(
            (
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "home_name"
            )
        )
    )

    print(
        "Returned to Home from Activity."
    )

    time.sleep(1)


def get_activity_scroll_view(
    driver
):
    """
    The inspected Activity hierarchy exposes operation_nested
    as the vertical ScrollView.
    """

    scroll_views = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "operation_nested"
    )

    if scroll_views:
        return scroll_views[0]

    # Generic fallback.
    scroll_views = driver.find_elements(
        AppiumBy.XPATH,
        '//*[@scrollable="true"]'
    )

    if scroll_views:
        return scroll_views[0]

    return None


def scroll_activity_to_top(
    driver
):
    """
    Reset the Activity content to the top before each date is read.
    """

    for _ in range(12):
        scroll_view = get_activity_scroll_view(
            driver
        )

        if scroll_view is None:
            return

        before = driver.page_source

        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId":
                        scroll_view.id,

                    "direction":
                        "up",

                    "percent":
                        0.80
                }
            )

        except Exception:
            return

        time.sleep(0.35)

        after = driver.page_source

        if after == before:
            break


def collect_current_activity_view(
    driver,
    record
):
    """
    Collect every requested Activity field currently exposed in the
    Android hierarchy.

    Raw values are deliberately preserved exactly as exposed by CIRCUL,
    e.g.:
        45kcal
        20min
        0.9miles
        62bpm

    This becomes the Activity portion of the Original dataset.
    """

    for (
        field,
        short_id
    ) in ACTIVITY_RESOURCE_IDS.items():

        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            + short_id
        )

        if value is not None:
            record[
                field
            ] = value


def extract_activity_current_date(
    driver,
    target_date
):
    """
    Extract the 18 requested Activity variables for the currently
    selected Activity date.
    """

    record = empty_activity_record(
        target_date,
        status="Pending"
    )

    scroll_activity_to_top(
        driver
    )

    collect_current_activity_view(
        driver,
        record
    )

    max_scrolls = 12

    for scroll_number in range(
        max_scrolls
    ):
        missing_fields = [
            field
            for field in ACTIVITY_RESOURCE_IDS
            if record.get(
                field
            ) in {
                None,
                ""
            }
        ]

        if not missing_fields:
            break

        scroll_view = get_activity_scroll_view(
            driver
        )

        if scroll_view is None:
            break

        before = driver.page_source

        can_scroll_more = driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId":
                    scroll_view.id,

                "direction":
                    "down",

                "percent":
                    0.55
            }
        )

        time.sleep(0.55)

        # Always inspect the new viewport. Appium can return False on
        # the final gesture even when the screen actually moved.
        collect_current_activity_view(
            driver,
            record
        )

        after = driver.page_source

        print(
            f"Activity detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        if after == before:
            break

    collect_current_activity_view(
        driver,
        record
    )

    found_count = sum(
        1
        for field in ACTIVITY_RESOURCE_IDS
        if record.get(
            field
        )
        not in {
            None,
            ""
        }
    )

    if found_count == len(
        ACTIVITY_RESOURCE_IDS
    ):
        record[
            "status"
        ] = "Extracted"

    elif found_count > 0:
        record[
            "status"
        ] = "Partial"

    else:
        record[
            "status"
        ] = "No Data"

    print(
        "\nActivity data extracted:"
    )

    for field in ACTIVITY_TEMPLATE_FIELDS:
        print(
            f"  {field}: "
            f"{record.get(field)}"
        )

    print(
        "  status:",
        record.get(
            "status"
        )
    )

    return record



def _workout_card_text(
    card,
    short_id
):
    """Return one workout summary value from a workout card."""

    elements = card.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        + short_id
    )

    for element in elements:
        try:
            value = element.text.strip()
        except Exception:
            continue

        if value:
            return value

    return None


def get_visible_activity_workout_cards(
    driver
):
    """
    Return visible clickable workout rows from the Workouts RecyclerView.

    Important: this does not depend on the title being exactly
    "Auto detected", so another workout type can still be discovered.
    """

    containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "operation_record_rv"
    )

    cards = []

    for container in containers:
        try:
            children = container.find_elements(
                AppiumBy.XPATH,
                './*[@clickable="true"]'
            )
        except Exception:
            continue

        for child in children:
            try:
                titles = child.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "operation_record_title"
                )
            except Exception:
                titles = []

            if titles:
                cards.append(
                    child
                )

    return cards


def extract_workout_summary_from_card(
    card,
    target_date
):
    """Extract one workout summary row from Activity -> Workouts."""

    record = {
        "date":
            target_date.isoformat(),

        "workout_index":
            None
    }

    for (
        field,
        short_id
    ) in WORKOUT_SUMMARY_RESOURCE_IDS.items():

        record[
            field
        ] = _workout_card_text(
            card,
            short_id
        )

    return record


def workout_summary_signature(
    record
):
    """Stable identity used to de-duplicate and re-find one workout."""

    return tuple(
        str(
            record.get(
                field
            )
            or ""
        ).strip()
        for field in (
            "type",
            "time_range",
            "workout_time",
            "activity_burn",
            "total_steps",
            "avg_hr"
        )
    )


def discover_activity_workout_summaries(
    driver,
    target_date
):
    """
    Scan the Activity page from top to bottom and collect every workout
    shown in the Workouts section.

    The discovery order is preserved so Workout 1 / 2 / 3 follows the
    same top-to-bottom order shown by CIRCUL.
    """

    scroll_activity_to_top(
        driver
    )

    time.sleep(0.4)

    records = []
    seen = set()

    max_scrolls = 20

    for scroll_number in range(
        max_scrolls + 1
    ):
        cards = (
            get_visible_activity_workout_cards(
                driver
            )
        )

        for card in cards:
            summary = (
                extract_workout_summary_from_card(
                    card,
                    target_date
                )
            )

            signature = (
                workout_summary_signature(
                    summary
                )
            )

            if (
                any(signature)
                and signature not in seen
            ):
                seen.add(
                    signature
                )

                records.append(
                    summary
                )

        scroll_view = get_activity_scroll_view(
            driver
        )

        if scroll_view is None:
            break

        before = driver.page_source

        try:
            can_scroll_more = (
                driver.execute_script(
                    "mobile: scrollGesture",
                    {
                        "elementId":
                            scroll_view.id,

                        "direction":
                            "down",

                        "percent":
                            0.50
                    }
                )
            )

        except Exception:
            break

        time.sleep(0.5)

        after = driver.page_source

        if after == before:
            break

        if not can_scroll_more:
            # The final gesture can still move the page. The next loop
            # reads that final viewport before another gesture is tried.
            continue

    for index, record in enumerate(
        records,
        start=1
    ):
        record[
            "workout_index"
        ] = index

    print(
        f"\nWorkouts found for "
        f"{target_date.isoformat()}: "
        f"{len(records)}"
    )

    for record in records:
        print(
            f"  Workout "
            f"{record['workout_index']}: "
            f"{record.get('type')} | "
            f"{record.get('time_range')} | "
            f"{record.get('workout_time')} | "
            f"{record.get('activity_burn')} | "
            f"{record.get('total_steps')} | "
            f"{record.get('avg_hr')}"
        )

    return records


def find_workout_card_by_summary(
    driver,
    summary
):
    """Re-find one previously discovered workout on Activity."""

    target_signature = (
        workout_summary_signature(
            summary
        )
    )

    scroll_activity_to_top(
        driver
    )

    time.sleep(0.35)

    for _ in range(22):
        cards = (
            get_visible_activity_workout_cards(
                driver
            )
        )

        for card in cards:
            current_summary = (
                extract_workout_summary_from_card(
                    card,
                    date.fromisoformat(
                        summary[
                            "date"
                        ]
                    )
                )
            )

            if (
                workout_summary_signature(
                    current_summary
                )
                == target_signature
            ):
                return card

        scroll_view = get_activity_scroll_view(
            driver
        )

        if scroll_view is None:
            return None

        before = driver.page_source

        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId":
                        scroll_view.id,

                    "direction":
                        "down",

                    "percent":
                        0.45
                }
            )

        except Exception:
            return None

        time.sleep(0.45)

        if driver.page_source == before:
            return None

    return None


def click_activity_workout_card(
    driver,
    card
):
    """Click a workout card with coordinate fallback."""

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
                    + int(
                        rect["width"]
                        * 0.62
                    ),

                "y":
                    rect["y"]
                    + int(
                        rect["height"]
                        * 0.28
                    )
            }
        )


def wait_for_workout_detail(
    driver,
    timeout=10
):
    """Wait for the workout detail ScrollView detected in inspection."""

    deadline = (
        time.time()
        + timeout
    )

    detail_id = (
        "com.circul.zg29:id/"
        "operation_record_detail_nested"
    )

    while time.time() < deadline:
        try:
            if driver.find_elements(
                AppiumBy.ID,
                detail_id
            ):
                return True

        except Exception:
            pass

        time.sleep(0.3)

    return False


def make_workout_detail_record(
    target_date,
    summary,
    status="Pending"
):
    """Create one Workout Detail row with summary values as fallbacks."""

    time_range = (
        summary.get(
            "time_range"
        )
        or ""
    )

    start_time = (
        time_range.split(
            " - ",
            1
        )[0].strip()
        if time_range
        else ""
    )

    fallback_datetime = None

    if start_time:
        fallback_datetime = (
            target_date.strftime(
                "%b %d, %Y, "
            )
            + start_time
        )

    record = {
        "date":
            target_date.isoformat(),

        "workout_index":
            summary.get(
                "workout_index"
            ),

        "type":
            summary.get(
                "type"
            ),

        "time_range":
            summary.get(
                "time_range"
            ),

        "date_time":
            fallback_datetime,

        "total_workout_time":
            summary.get(
                "workout_time"
            ),

        "average_hr":
            summary.get(
                "avg_hr"
            ),

        "activity_burn":
            summary.get(
                "activity_burn"
            ),

        "max_hr":
            None,

        "steps":
            summary.get(
                "total_steps"
            ),

        "cadence":
            None,

        "hr_avg":
            parse_first_number(
                summary.get(
                    "avg_hr"
                )
            ),

        "hr_max":
            None,

        "hr_lowest":
            None,

        "steps_max":
            None,

        "steps_lowest":
            None,

        "steps_total":
            parse_first_number(
                summary.get(
                    "total_steps"
                )
            ),

        "intensity_high":
            None,

        "intensity_low":
            None,

        "intensity_activity":
            None,

        "status":
            status
    }

    return record


def collect_current_workout_detail_view(
    driver,
    record
):
    """Collect all requested workout-detail values in this viewport."""

    for (
        field,
        short_id
    ) in WORKOUT_DETAIL_RESOURCE_IDS.items():

        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            + short_id
        )

        if value is not None:
            record[
                field
            ] = value


def extract_current_workout_detail(
    driver,
    target_date,
    summary
):
    """Extract the complete structured detail for one opened workout."""

    record = make_workout_detail_record(
        target_date,
        summary,
        status="Pending"
    )

    max_scrolls = 12

    for scroll_number in range(
        max_scrolls
    ):
        collect_current_workout_detail_view(
            driver,
            record
        )

        scroll_views = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "operation_record_detail_nested"
        )

        if not scroll_views:
            break

        before = driver.page_source

        try:
            can_scroll_more = (
                driver.execute_script(
                    "mobile: scrollGesture",
                    {
                        "elementId":
                            scroll_views[0].id,

                        "direction":
                            "down",

                        "percent":
                            0.50
                    }
                )
            )

        except Exception:
            break

        time.sleep(0.5)

        after = driver.page_source

        print(
            f"Workout {summary.get('workout_index')} "
            f"detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        if after == before:
            break

    collect_current_workout_detail_view(
        driver,
        record
    )

    required_fields = [
        field
        for field in WORKOUT_DETAIL_FIELDS
        if field != "cadence"
    ]

    found_count = sum(
        1
        for field in required_fields
        if record.get(
            field
        )
        not in {
            None,
            ""
        }
    )

    if found_count == len(
        required_fields
    ):
        record[
            "status"
        ] = "Extracted"

    elif found_count > 0:
        record[
            "status"
        ] = "Partial"

    else:
        record[
            "status"
        ] = "No Data"

    print(
        f"\nWorkout Detail extracted "
        f"for workout "
        f"{summary.get('workout_index')}:"
    )

    for field in WORKOUT_DETAIL_FIELDS:
        print(
            f"  {field}: "
            f"{record.get(field)}"
        )

    print(
        "  status:",
        record.get(
            "status"
        )
    )

    return record


def return_to_activity_after_workout(
    driver,
    wait,
    target_date
):
    """Return from one workout detail to the same Activity date."""

    try:
        back_buttons = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "bar_back"
        )

        if back_buttons:
            back_buttons[0].click()
        else:
            driver.back()

    except Exception:
        driver.back()

    deadline = (
        time.time()
        + 8
    )

    while time.time() < deadline:
        try:
            title = get_optional_text_by_id(
                driver,
                "com.circul.zg29:id/"
                "bar_start_text"
            )

            if title == "Activity":
                time.sleep(0.5)
                return True

        except Exception:
            pass

        time.sleep(0.3)

    # Last-resort recovery. Re-open Activity and restore the same date.
    print(
        "WARNING: Could not confirm return to Activity. "
        "Recovering Activity page..."
    )

    open_home(
        driver
    )

    open_activity_detail(
        driver
    )

    open_calendar(
        driver,
        wait
    )

    select_date(
        driver,
        wait,
        target_date
    )

    time.sleep(0.8)

    return True


def extract_workouts_current_date(
    driver,
    wait,
    target_date
):
    """
    Discover all workouts at the bottom of Activity and open each one.

    Returns:
        summary_records, detail_records
    """

    summaries = (
        discover_activity_workout_summaries(
            driver,
            target_date
        )
    )

    details = []

    for summary in summaries:
        print(
            "\n"
            + "-" * 60
        )

        print(
            f"OPENING WORKOUT "
            f"{summary.get('workout_index')}: "
            f"{summary.get('type')} | "
            f"{summary.get('time_range')}"
        )

        detail_record = (
            make_workout_detail_record(
                target_date,
                summary,
                status="Pending"
            )
        )

        detail_opened = False

        try:
            card = find_workout_card_by_summary(
                driver,
                summary
            )

            if card is None:
                raise RuntimeError(
                    "Could not re-find workout card "
                    "on Activity."
                )

            click_activity_workout_card(
                driver,
                card
            )

            if not wait_for_workout_detail(
                driver,
                timeout=10
            ):
                raise RuntimeError(
                    "Workout card was clicked, but "
                    "workout detail did not open."
                )

            detail_opened = True

            detail_record = (
                extract_current_workout_detail(
                    driver,
                    target_date,
                    summary
                )
            )

        except Exception as error:
            print(
                "WORKOUT DETAIL ERROR:",
                type(error).__name__,
                error
            )

            detail_record[
                "status"
            ] = (
                "Detail extraction failed: "
                f"{type(error).__name__}"
            )

            safe_index = (
                summary.get(
                    "workout_index"
                )
                or 0
            )

            try:
                driver.save_screenshot(
                    f"debug_workout_"
                    f"{target_date.isoformat()}_"
                    f"{safe_index}.png"
                )

                with open(
                    f"debug_workout_"
                    f"{target_date.isoformat()}_"
                    f"{safe_index}.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

            except Exception:
                pass

        finally:
            should_return = detail_opened

            if not should_return:
                try:
                    should_return = bool(
                        driver.find_elements(
                            AppiumBy.ID,
                            "com.circul.zg29:id/"
                            "operation_record_detail_nested"
                        )
                    )
                except Exception:
                    should_return = False

            if should_return:
                try:
                    return_to_activity_after_workout(
                        driver,
                        wait,
                        target_date
                    )

                except Exception as recovery_error:
                    print(
                        "WARNING: Workout return/recovery failed:",
                        type(recovery_error).__name__,
                        recovery_error
                    )

        details.append(
            detail_record
        )

    # Leave Activity in a predictable position for the next date.
    try:
        scroll_activity_to_top(
            driver
        )
    except Exception:
        pass

    return (
        summaries,
        details
    )


def extract_all_activity_records(
    driver,
    wait
):
    """
    Activity phase.

    Workflow:
        Home
        -> Activity
        -> select each requested date
        -> extract daily Activity summary
        -> scroll to Workouts
        -> discover every workout
        -> open each workout and extract detail
        -> return Home

    Returns:
        activity_records,
        workout_summary_records,
        workout_detail_records
    """

    records = []
    workout_summaries = []
    workout_details = []

    print("\n")
    print("#" * 70)
    print(
        "STARTING ACTIVITY EXTRACTION PHASE"
    )
    print("#" * 70)

    open_home(
        driver
    )

    open_activity_detail(
        driver
    )

    try:
        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n" + "=" * 60)

            print(
                f"PROCESSING ACTIVITY DATE: "
                f"{target_date.isoformat()}"
            )

            print("=" * 60)

            open_calendar(
                driver,
                wait
            )

            select_date(
                driver,
                wait,
                target_date
            )

            # Give the Activity values time to refresh.
            time.sleep(1.5)

            record = extract_activity_current_date(
                driver,
                target_date
            )

            records.append(
                record
            )

            (
                day_workout_summaries,
                day_workout_details
            ) = extract_workouts_current_date(
                driver,
                wait,
                target_date
            )

            workout_summaries.extend(
                day_workout_summaries
            )

            workout_details.extend(
                day_workout_details
            )

    finally:
        try:
            return_to_home_from_activity(
                driver
            )

        except Exception as error:
            print(
                "WARNING: Could not return "
                "to Home from Activity:",
                error
            )

    return (
        records,
        workout_summaries,
        workout_details
    )


def build_activity_error_records(
    error
):
    """
    If the entire Activity phase fails, preserve all earlier data and
    create one blank Activity row per requested date.
    """

    status = (
        "Activity phase failed: "
        f"{type(error).__name__}"
    )

    return [
        empty_activity_record(
            target_date,
            status=status
        )
        for target_date in date_range(
            START_DATE,
            END_DATE
        )
    ]



# ============================================================
# Insight - Body Energy + Heart Health Predictions
# ============================================================

BODY_ENERGY_FIELDS = [
    "date",
    "body_energy",
    "maximum",
    "minimum",
    "restored",
    "expended",
    "max_mental_stress",
    "mean_mental_stress",
    "max_physical_stress",
    "mean_physical_stress"
]


HEART_HEALTH_FIELDS = [
    "date",
    "heart_health_prediction",
    "avg_hr",
    "max_hr",
    "rest_hr",
    "avg_hr_active"
]


def empty_body_energy_record(
    target_date,
    status="No Data"
):
    record = {
        field: None
        for field in BODY_ENERGY_FIELDS
    }

    record["date"] = (
        target_date.isoformat()
    )

    record["status"] = status

    return record


def empty_heart_health_record(
    target_date,
    status="No Data"
):
    record = {
        field: None
        for field in HEART_HEALTH_FIELDS
    }

    record["date"] = (
        target_date.isoformat()
    )

    record["status"] = status

    return record


def normalize_insight_raw_value(
    value
):
    """
    Preserve the app's raw value for the Original worksheet while
    representing explicit missing-value markers as None/blank.
    """

    if value is None:
        return None

    value = str(
        value
    ).strip()

    if (
        not value
        or re.fullmatch(
            r"--(?:[A-Za-z%°²/]+)?",
            value
        )
    ):
        return None

    return value


def _parse_android_bounds(
    bounds_text
):
    """
    Convert Android bounds text:
        [x1,y1][x2,y2]
    into a rectangle dictionary.
    """

    if not bounds_text:
        return None

    match = re.fullmatch(
        r"\[(\d+),(\d+)\]"
        r"\[(\d+),(\d+)\]",
        bounds_text.strip()
    )

    if not match:
        return None

    x1, y1, x2, y2 = (
        int(value)
        for value in match.groups()
    )

    return {
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "width": x2 - x1,
        "height": y2 - y1,
        "center_x": (x1 + x2) // 2,
        "center_y": (y1 + y2) // 2
    }


def open_insight(
    driver
):
    """
    Open the Insight bottom tab.

    If the app is currently inside another detail page, press Back
    until the bottom navigation is available.
    """

    insight_tab_id = (
        "com.circul.zg29:id/"
        "tab_insight_linear"
    )

    insight_root_id = (
        "com.circul.zg29:id/"
        "insight_rv"
    )

    max_back_attempts = 5

    for attempt in range(
        max_back_attempts + 1
    ):
        tabs = driver.find_elements(
            AppiumBy.ID,
            insight_tab_id
        )

        if tabs:
            tabs[0].click()

            WebDriverWait(
                driver,
                10
            ).until(
                EC.presence_of_element_located(
                    (
                        AppiumBy.ID,
                        insight_root_id
                    )
                )
            )

            print("Insight opened.")

            time.sleep(1.5)

            return

        if attempt < max_back_attempts:
            driver.back()
            time.sleep(1)

    raise RuntimeError(
        "Could not navigate to Insight."
    )


def get_insight_scroll_view(
    driver
):
    """
    Return the largest visible vertical ScrollView on Insight.

    Using the concrete ScrollView avoids the generic UiScrollable
    behavior that can accidentally move a ViewPager horizontally.
    """

    candidates = driver.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.ScrollView"
    )

    best = None
    best_area = -1

    for element in candidates:
        try:
            rect = element.rect

            area = (
                rect["width"]
                * rect["height"]
            )

            if (
                rect["width"] > 0
                and rect["height"] > 0
                and area > best_area
            ):
                best = element
                best_area = area

        except Exception:
            continue

    return best


def scroll_insight_once(
    driver,
    direction="down",
    percent=0.35
):
    """
    Perform one controlled vertical scroll on Insight.
    """

    scroll_view = get_insight_scroll_view(
        driver
    )

    if scroll_view is None:
        return False

    before = driver.page_source

    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId":
                    scroll_view.id,

                "direction":
                    direction,

                "percent":
                    percent
            }
        )

    except Exception:
        rect = scroll_view.rect

        swipe_direction = (
            "up"
            if direction == "down"
            else "down"
        )

        driver.execute_script(
            "mobile: swipeGesture",
            {
                "left":
                    rect["x"],

                "top":
                    rect["y"],

                "width":
                    rect["width"],

                "height":
                    rect["height"],

                "direction":
                    swipe_direction,

                "percent":
                    min(
                        max(percent, 0.20),
                        0.80
                    )
            }
        )

    time.sleep(0.6)

    after = driver.page_source

    return (
        after != before
    )


def scroll_insight_to_top(
    driver
):
    """
    Reset Insight to the top before locating a card.
    """

    for _ in range(20):
        moved = scroll_insight_once(
            driver,
            direction="up",
            percent=0.80
        )

        if not moved:
            break


def _find_visible_exact_text(
    driver,
    text
):
    elements = driver.find_elements(
        AppiumBy.XPATH,
        f'//*[@text="{text}"]'
    )

    for element in elements:
        try:
            if element.is_displayed():
                return element

        except Exception:
            continue

    return None


def bring_insight_title_into_working_position(
    driver,
    title_text
):
    """
    Bring a card title into a stable upper/middle viewport position.

    The extra positioning step leaves enough screen space below the
    title for the card's More/Collapse control and detail rows.
    """

    scroll_insight_to_top(
        driver
    )

    for _ in range(20):
        title_element = (
            _find_visible_exact_text(
                driver,
                title_text
            )
        )

        if title_element is not None:
            try:
                rect = title_element.rect

                if rect["y"] <= 900:
                    return True

            except Exception:
                return True

            moved = scroll_insight_once(
                driver,
                direction="down",
                percent=0.22
            )

            if not moved:
                return True

            continue

        moved = scroll_insight_once(
            driver,
            direction="down",
            percent=0.42
        )

        if not moved:
            break

    return False


def _inspect_insight_card_state(
    driver,
    title_text
):
    """
    Inspect the current XML hierarchy for one Insight card.

    Returns:
        {
            "found": bool,
            "expanded": bool,
            "more_bounds": rect-or-None,
            "collapse_bounds": rect-or-None
        }
    """

    result = {
        "found": False,
        "expanded": False,
        "more_bounds": None,
        "collapse_bounds": None
    }

    try:
        root = ET.fromstring(
            driver.page_source
        )

    except Exception:
        return result

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    title_node = None

    for node in root.iter():
        if (
            node.attrib.get(
                "text",
                ""
            ).strip()
            == title_text
        ):
            title_node = node
            break

    if title_node is None:
        return result

    result["found"] = True

    card = title_node

    while card is not None:
        if (
            card.tag
            == "android.widget.FrameLayout"
            and
            card.attrib.get(
                "clickable"
            )
            == "true"
        ):
            break

        card = parent_map.get(
            card
        )

    # XML virtualization can occasionally hide or flatten ancestors.
    # If a clickable FrameLayout cannot be recovered, fall back to
    # geometry-based visible controls below the title.
    if card is None:
        title_bounds = _parse_android_bounds(
            title_node.attrib.get(
                "bounds"
            )
        )

        if title_bounds is None:
            return result

        controls = []

        for node in root.iter():
            control_text = (
                node.attrib.get(
                    "text",
                    ""
                ).strip()
            )

            if control_text not in {
                "More",
                "Collapse"
            }:
                continue

            bounds = _parse_android_bounds(
                node.attrib.get(
                    "bounds"
                )
            )

            if (
                bounds
                and bounds["center_y"]
                > title_bounds["center_y"]
            ):
                controls.append(
                    (
                        bounds["center_y"]
                        - title_bounds["center_y"],
                        control_text,
                        bounds
                    )
                )

        if controls:
            controls.sort(
                key=lambda item: item[0]
            )

            _, control_text, bounds = (
                controls[0]
            )

            if control_text == "More":
                result[
                    "more_bounds"
                ] = bounds

            else:
                result[
                    "collapse_bounds"
                ] = bounds
                result[
                    "expanded"
                ] = True

        return result

    # Any exposed detail slide row confirms expansion even when the
    # Collapse control is below the viewport.
    slide_title_id = (
        "com.circul.zg29:id/"
        "insight_slide_title"
    )

    for node in card.iter():
        resource_id = (
            node.attrib.get(
                "resource-id",
                ""
            )
        )

        node_text = (
            node.attrib.get(
                "text",
                ""
            ).strip()
        )

        if node_text == "More":
            result[
                "more_bounds"
            ] = _parse_android_bounds(
                node.attrib.get(
                    "bounds"
                )
            )

        elif node_text == "Collapse":
            result[
                "collapse_bounds"
            ] = _parse_android_bounds(
                node.attrib.get(
                    "bounds"
                )
            )

            result[
                "expanded"
            ] = True

        if node_text == "More":
            result[
                "more_bounds"
            ] = _parse_android_bounds(
                node.attrib.get(
                    "bounds"
                )
            )

        elif node_text == "Collapse":
            result[
                "collapse_bounds"
            ] = _parse_android_bounds(
                node.attrib.get(
                    "bounds"
                )
            )

            result[
                "expanded"
            ] = True

    return result


def ensure_insight_card_expanded(
    driver,
    title_text
):
    """
    Ensure Body Energy or Heart health predictions is expanded.

    This intentionally avoids Appium ancestor XPath traversal.
    The inspected CIRCUL hierarchy exposes the card control in XML,
    so the function uses XML state plus coordinate clicking.
    """

    found = (
        bring_insight_title_into_working_position(
            driver,
            title_text
        )
    )

    if not found:
        raise RuntimeError(
            f'Could not find "{title_text}" on Insight.'
        )

    for attempt in range(14):
        state = _inspect_insight_card_state(
            driver,
            title_text
        )

        if (
                state["found"]
                and state["collapse_bounds"]
        ):
            print(
                f"{title_text} expansion confirmed "
                "by Collapse control."
            )

            return True

        more_bounds = state.get(
            "more_bounds"
        )

        if more_bounds:
            print(
                f'Clicking More for "{title_text}"...'
            )

            driver.execute_script(
                "mobile: clickGesture",
                {
                    "x":
                        more_bounds["center_x"],

                    "y":
                        more_bounds["center_y"]
                }
            )

            time.sleep(1.8)

            # Expansion changes the card height substantially.
            # Reposition the title, then require the real
            # Collapse control before declaring success.
            bring_insight_title_into_working_position(
                driver,
                title_text
            )

            verify_state = _inspect_insight_card_state(
                driver,
                title_text
            )

            if verify_state.get(
                    "collapse_bounds"
            ):
                print(
                    f"{title_text} expanded successfully."
                )

                return True

            print(
                f'WARNING: More for "{title_text}" was clicked, '
                "but Collapse is not visible yet. "
                "Continuing search..."
            )

        if attempt < 13:
            moved = scroll_insight_once(
                driver,
                direction="down",
                percent=0.18
            )

            if not moved:
                repositioned = (
                    bring_insight_title_into_working_position(
                        driver,
                        title_text
                    )
                )

                if not repositioned:
                    break

    raise RuntimeError(
        f'Could not expand "{title_text}".'
    )


def _parse_insight_page_values(
    driver
):
    """
    Parse the currently exposed Insight hierarchy.

    Returns:
        resource_values:
            resource-id -> raw text

        slide_pairs:
            insight_slide_title -> insight_slide_value
    """

    resource_values = {}
    slide_pairs = {}

    try:
        root = ET.fromstring(
            driver.page_source
        )

    except Exception:
        return (
            resource_values,
            slide_pairs
        )

    parent_map = {
        child: parent
        for parent in root.iter()
        for child in parent
    }

    slide_title_id = (
        "com.circul.zg29:id/"
        "insight_slide_title"
    )

    slide_value_id = (
        "com.circul.zg29:id/"
        "insight_slide_value"
    )

    for node in root.iter():
        resource_id = (
            node.attrib.get(
                "resource-id",
                ""
            )
        )

        text_value = (
            node.attrib.get(
                "text",
                ""
            ).strip()
        )

        if (
            resource_id
            and text_value
        ):
            resource_values[
                resource_id
            ] = text_value

        if (
            resource_id
            != slide_title_id
            or not text_value
        ):
            continue

        parent = parent_map.get(
            node
        )

        if parent is None:
            continue

        raw_value = None

        for child in parent.iter():
            if (
                child.attrib.get(
                    "resource-id"
                )
                == slide_value_id
            ):
                raw_value = (
                    child.attrib.get(
                        "text",
                        ""
                    ).strip()
                )

                break

        slide_pairs[
            text_value
        ] = raw_value

    return (
        resource_values,
        slide_pairs
    )


def _collect_body_energy_view(
    driver,
    record,
    observed_fields
):
    (
        resource_values,
        slide_pairs
    ) = _parse_insight_page_values(
        driver
    )

    prefix = (
        "com.circul.zg29:id/"
    )

    summary_map = {
        "body_energy":
            prefix
            + "insight_energy_current",

        "restored":
            prefix
            + "insight_energy_restored",

        "expended":
            prefix
            + "insight_energy_expended"
    }

    for (
        field,
        resource_id
    ) in summary_map.items():
        if resource_id in resource_values:
            observed_fields.add(
                field
            )

            record[field] = (
                normalize_insight_raw_value(
                    resource_values[
                        resource_id
                    ]
                )
            )

    pair_map = {
        "Maximum":
            "maximum",

        "Minimum":
            "minimum",

        "Restored":
            "restored",

        "Expended":
            "expended",

        "Max mental stress":
            "max_mental_stress",

        "Mean mental stress":
            "mean_mental_stress",

        "Max physical stress":
            "max_physical_stress",

        "Mean physical stress":
            "mean_physical_stress"
    }

    for (
        title,
        field
    ) in pair_map.items():
        if title in slide_pairs:
            observed_fields.add(
                field
            )

            record[field] = (
                normalize_insight_raw_value(
                    slide_pairs[
                        title
                    ]
                )
            )


def _collect_heart_health_view(
    driver,
    record,
    observed_fields
):
    (
        resource_values,
        slide_pairs
    ) = _parse_insight_page_values(
        driver
    )

    prefix = (
        "com.circul.zg29:id/"
    )

    summary_map = {
        "heart_health_prediction":
            prefix
            + "insight_hr_score",

        "avg_hr_active":
            prefix
            + "insight_hr_avg_hr",

        "max_hr":
            prefix
            + "insight_hr_max_hr",

        "rest_hr":
            prefix
            + "insight_hr_rest_hr"
    }

    for (
        field,
        resource_id
    ) in summary_map.items():
        if resource_id in resource_values:
            observed_fields.add(
                field
            )

            record[field] = (
                normalize_insight_raw_value(
                    resource_values[
                        resource_id
                    ]
                )
            )

    pair_map = {
        "Avg HR":
            "avg_hr",

        "Max HR":
            "max_hr",

        "Rest HR":
            "rest_hr",

        "Avg HR(active)":
            "avg_hr_active"
    }

    for (
        title,
        field
    ) in pair_map.items():
        if title in slide_pairs:
            observed_fields.add(
                field
            )

            record[field] = (
                normalize_insight_raw_value(
                    slide_pairs[
                        title
                    ]
                )
            )


def extract_body_energy_current_date(
        driver,
        target_date
):
    """
    Extract all requested Body Energy fields for the selected date.
    """

    record = empty_body_energy_record(
        target_date,
        status="Pending"
    )

    ensure_insight_card_expanded(
        driver,
        "Body Energy"
    )

    # Reposition to the card title so both summary and detail rows can
    # be collected as the page is moved downward.
    if not bring_insight_title_into_working_position(
            driver,
            "Body Energy"
    ):
        raise RuntimeError(
            "Body Energy card disappeared after expansion."
        )

    observed_fields = set()

    expected_fields = set(
        BODY_ENERGY_FIELDS
    ) - {
                          "date"
                      }

    for _ in range(12):

        _collect_body_energy_view(
            driver,
            record,
            observed_fields
        )

        if (
                expected_fields
                <= observed_fields
        ):
            break

        moved = scroll_insight_once(
            driver,
            direction="down",
            percent=0.24
        )

        if not moved:
            break

    _collect_body_energy_view(
        driver,
        record,
        observed_fields
    )

    if (
            expected_fields
            <= observed_fields
    ):
        record[
            "status"
        ] = "Extracted"

    elif observed_fields:
        record[
            "status"
        ] = "Partial"

    else:
        record[
            "status"
        ] = "No Data"

    print(
        "\nBody Energy data extracted:"
    )

    for field in BODY_ENERGY_FIELDS:
        print(
            f"  {field}: "
            f"{record.get(field)}"
        )

    print(
        "  status:",
        record.get(
            "status"
        )
    )

    return record


def extract_heart_health_current_date(
    driver,
    target_date
):
    """
    Extract all structured Heart health predictions fields.

    The chart-only Avg value is intentionally not included because the
    inspected Android hierarchy exposes the chart as a custom View but
    does not expose that plotted annotation as structured text.
    """

    record = empty_heart_health_record(
        target_date,
        status="Pending"
    )

    ensure_insight_card_expanded(
        driver,
        "Heart health predictions"
    )

    if not bring_insight_title_into_working_position(
        driver,
        "Heart health predictions"
    ):
        raise RuntimeError(
            "Heart health predictions card disappeared "
            "after expansion."
        )

    observed_fields = set()

    expected_fields = set(
        HEART_HEALTH_FIELDS
    ) - {
        "date"
    }

    for _ in range(10):
        _collect_heart_health_view(
            driver,
            record,
            observed_fields
        )

        if (
            expected_fields
            <= observed_fields
        ):
            break

        moved = scroll_insight_once(
            driver,
            direction="down",
            percent=0.24
        )

        if not moved:
            break

    _collect_heart_health_view(
        driver,
        record,
        observed_fields
    )

    if (
        expected_fields
        <= observed_fields
    ):
        record[
            "status"
        ] = "Extracted"

    elif observed_fields:
        record[
            "status"
        ] = "Partial"

    else:
        record[
            "status"
        ] = "No Data"

    print(
        "\nHeart Health Predictions data extracted:"
    )

    for field in HEART_HEALTH_FIELDS:
        print(
            f"  {field}: "
            f"{record.get(field)}"
        )

    print(
        "  status:",
        record.get(
            "status"
        )
    )

    return record


def extract_all_insight_records(
    driver,
    wait
):
    """
    Phase 4.

    Workflow:
        Insight
        -> select each requested date
        -> Body Energy
        -> Heart health predictions

    Returns:
        body_energy_records,
        heart_health_records
    """

    body_energy_records = []
    heart_health_records = []

    print("\n")
    print("#" * 70)
    print(
        "STARTING INSIGHT EXTRACTION PHASE"
    )
    print("#" * 70)

    open_insight(
        driver
    )

    try:
        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n" + "=" * 60)

            print(
                f"PROCESSING INSIGHT DATE: "
                f"{target_date.isoformat()}"
            )

            print("=" * 60)

            # Date tabs/calendar remain fixed at the top of Insight,
            # so the existing shared calendar workflow can be reused.
            open_calendar(
                driver,
                wait
            )

            select_date(
                driver,
                wait,
                target_date
            )

            time.sleep(1.5)

            try:
                body_record = (
                    extract_body_energy_current_date(
                        driver,
                        target_date
                    )
                )

            except Exception as error:
                print(
                    "BODY ENERGY ERROR:",
                    type(error).__name__,
                    error
                )

                body_record = (
                    empty_body_energy_record(
                        target_date,
                        status=(
                            "Body Energy extraction failed: "
                            f"{type(error).__name__}"
                        )
                    )
                )

            body_energy_records.append(
                body_record
            )

            try:
                heart_record = (
                    extract_heart_health_current_date(
                        driver,
                        target_date
                    )
                )

            except Exception as error:
                print(
                    "HEART HEALTH ERROR:",
                    type(error).__name__,
                    error
                )

                heart_record = (
                    empty_heart_health_record(
                        target_date,
                        status=(
                            "Heart Health extraction failed: "
                            f"{type(error).__name__}"
                        )
                    )
                )

            heart_health_records.append(
                heart_record
            )

    finally:
        try:
            open_home(
                driver
            )

        except Exception as error:
            print(
                "WARNING: Could not return "
                "to Home from Insight:",
                error
            )

    return (
        body_energy_records,
        heart_health_records
    )


def build_body_energy_error_records(
    error
):
    status = (
        "Body Energy phase failed: "
        f"{type(error).__name__}"
    )

    return [
        empty_body_energy_record(
            target_date,
            status=status
        )
        for target_date in date_range(
            START_DATE,
            END_DATE
        )
    ]


def build_heart_health_error_records(
    error
):
    status = (
        "Heart Health phase failed: "
        f"{type(error).__name__}"
    )

    return [
        empty_heart_health_record(
            target_date,
            status=status
        )
        for target_date in date_range(
            START_DATE,
            END_DATE
        )
    ]


# ============================================================
# Build One Sleep Template Row Per Date
# ============================================================

SLEEP_TEMPLATE_FIELDS = [
    "date",

    # Basic metrics
    "sdnn",
    "odi",
    "summary_avg_hr",
    "avg_spo2",

    # Sleep Debt
    "sleep_duration_time",
    "still_needed_time",

    # Time Ranges
    "sleep_apnea_time_range",
    "nap_time_range",

    # Sleep Stages
    "time_asleep",
    "awake_duration",
    "rem_duration",
    "light_duration",
    "deep_duration",
    "awake_percent",
    "rem_percent",
    "light_percent",
    "deep_percent",

    # SpO2 Trend
    "spo2_lt95_time",
    "spo2_lt90_time",
    "spo2_lt85_time",
    "spo2_lt80_time",
    "spo2_lt70_time",
    "spo2_lt60_time",
    "spo2_lt95_percent",
    "spo2_lt90_percent",
    "spo2_lt85_percent",
    "spo2_lt80_percent",
    "spo2_lt70_percent",
    "spo2_lt60_percent",
    "spo2_below_90_total_duration",

    # ODI Event Statistics
    "odi_lt95_frequency",
    "odi_lt90_frequency",
    "odi_lt85_frequency",
    "odi_lt80_frequency",
    "odi_lt70_frequency",
    "odi_lt60_frequency",
    "odi_lt95_percent",
    "odi_lt90_percent",
    "odi_lt85_percent",
    "odi_lt80_percent",
    "odi_lt70_percent",
    "odi_lt60_percent",
    "apnea_counts",

    # Heart rate
    "hr_avg",
    "hr_max",
    "hr_lowest",

    # Respiratory rate
    "resp_avg",
    "resp_max",
    "resp_lowest",

    # Sleep skin temperature
    "skin_temp_avg",
    "skin_temp_max",
    "skin_temp_lowest"
]


def has_value(value):
    return (
        value is not None
        and value != ""
    )


def combine_unique_text_values(
    records,
    field
):
    values = []

    for record in records:
        value = record.get(
            field
        )

        if not has_value(
            value
        ):
            continue

        text_value = str(
            value
        )

        for part in (
            text_value.split(";")
        ):
            part = part.strip()

            if (
                part
                and part not in values
            ):
                values.append(
                    part
                )

    if not values:
        return None

    return "; ".join(
        values
    )



# ============================================================
# Conversion Layer for Priority 2
# ============================================================
# IMPORTANT:
#   Extraction records are NOT modified here.
#   Original output is built first and kept unchanged.
#   Converted output is built from a deep copy and transformed only
#   immediately before Excel export.
# ============================================================


def parse_numeric_value(value):
    """
    Return a numeric int/float from a value that may contain a unit.

    Examples:
        77.3ms  -> 77.3
        59bpm   -> 59
        94%     -> 94
        96.7°F  -> 96.7
        153times -> 153

    This helper is used ONLY on fields that are known to be measurements.
    It is never applied to dates, clock times, or time ranges.
    """

    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return int(value)

    if isinstance(value, (int, float)):
        return value

    text = str(value).strip().replace(",", "")

    match = re.search(
        r"[-+]?\d+(?:\.\d+)?",
        text
    )

    if not match:
        return None

    number_text = match.group(0)

    try:
        number = float(number_text)
    except ValueError:
        return None

    if number.is_integer():
        return int(number)

    return number


def duration_to_minutes(value):
    """
    Convert a duration to numeric total minutes.

    Supported examples:
        7h22min       -> 442
        7 hr 22 min   -> 442
        15min         -> 15
        32min39s      -> 32.65
        1h42min12s    -> 102.2

    The returned value is NUMERIC ONLY: no "min" suffix.

    This function is called only for known duration fields, so clock
    times and ranges such as 21:54-08:59 are never passed into it.
    """

    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return int(value)

    if isinstance(value, (int, float)):
        # If the value is already numeric, treat it as minutes.
        return value

    text = str(value).strip().lower()

    # A plain numeric string is already minutes.
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text):
        return parse_numeric_value(text)

    hour_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|h)",
        text
    )

    minute_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|min|m)(?!s)",
        text
    )

    second_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|sec|s)",
        text
    )

    if not any((hour_match, minute_match, second_match)):
        return None

    hours = (
        float(hour_match.group(1))
        if hour_match
        else 0.0
    )

    minutes = (
        float(minute_match.group(1))
        if minute_match
        else 0.0
    )

    seconds = (
        float(second_match.group(1))
        if second_match
        else 0.0
    )

    total_minutes = (
        hours * 60.0
        + minutes
        + seconds / 60.0
    )

    total_minutes = round(
        total_minutes,
        2
    )

    if float(total_minutes).is_integer():
        return int(total_minutes)

    return total_minutes


def parse_bp_pair(value):
    """
    Convert a BP pair such as "95/57" into two numeric values.

    Returns:
        (95, 57)

    If a pair cannot be parsed, returns:
        (None, None)
    """

    if value is None or value == "":
        return None, None

    text = str(value).strip()

    match = re.search(
        r"([-+]?\d+(?:\.\d+)?)"
        r"\s*/\s*"
        r"([-+]?\d+(?:\.\d+)?)",
        text
    )

    if not match:
        return None, None

    return (
        parse_numeric_value(match.group(1)),
        parse_numeric_value(match.group(2))
    )


def convert_sleep_rows_for_analysis(rows):
    """
    Return a converted deep copy of daily Sleep rows.

    - Durations become numeric total minutes.
    - Measurement values become numeric only.
    - Date and clock-time ranges remain unchanged.
    - The input rows are never modified.
    """

    converted = copy.deepcopy(rows)

    duration_fields = {
        "sleep_duration_time",
        "still_needed_time",
        "time_asleep",
        "awake_duration",
        "rem_duration",
        "light_duration",
        "deep_duration",
        "spo2_lt95_time",
        "spo2_lt90_time",
        "spo2_lt85_time",
        "spo2_lt80_time",
        "spo2_lt70_time",
        "spo2_lt60_time",
        "spo2_below_90_total_duration"
    }

    text_fields = {
        "date",
        "sleep_apnea_time_range",
        "nap_time_range"
    }

    for row in converted:
        for field in SLEEP_TEMPLATE_FIELDS:
            value = row.get(field)

            if field in text_fields:
                # Preserve dates / exact clock-time ranges.
                continue

            if field in duration_fields:
                row[field] = duration_to_minutes(
                    value
                )

            else:
                row[field] = parse_numeric_value(
                    value
                )

    return converted


def build_converted_bp_records(bp_export_records):
    """
    Build the analysis-ready BP dataset without modifying Original.

    SBP/DBP become numeric values with units in headers.
    Recent Calibration pairs are split into numeric SBP/DBP columns so
    the Converted sheet does not contain values such as "95/57".
    """

    converted = []

    for record in copy.deepcopy(
        bp_export_records
    ):
        before_sbp, before_dbp = parse_bp_pair(
            record.get(
                "recent_calibration_before"
            )
        )

        after_sbp, after_dbp = parse_bp_pair(
            record.get(
                "recent_calibration_after"
            )
        )

        converted.append(
            {
                "date":
                    record.get("date"),

                "sbp":
                    parse_numeric_value(
                        record.get("sbp")
                    ),

                "sbp_measurement_time":
                    record.get(
                        "sbp_measurement_time"
                    ),

                "sbp_last_calibration_datetime":
                    record.get(
                        "sbp_last_calibration_datetime"
                    ),

                "dbp":
                    parse_numeric_value(
                        record.get("dbp")
                    ),

                "dbp_measurement_time":
                    record.get(
                        "dbp_measurement_time"
                    ),

                "dbp_last_calibration_datetime":
                    record.get(
                        "dbp_last_calibration_datetime"
                    ),

                "before_sbp":
                    before_sbp,

                "before_dbp":
                    before_dbp,

                "after_sbp":
                    after_sbp,

                "after_dbp":
                    after_dbp,

                "recent_calibration_datetime":
                    record.get(
                        "recent_calibration_datetime"
                    )
            }
        )

    return converted


def build_converted_hrv_records(all_hrv_records):
    """
    Return a converted deep copy of HRV records.

    All measurement fields are numeric only. Date remains unchanged.
    """

    converted = copy.deepcopy(
        all_hrv_records
    )

    for record in converted:
        for field in (
            "analyze_heartbeat_count",
            "average_heart_rate",
            "maximum_rr_interval",
            "slowest_heart_rate",
            "fastest_heart_rate",
            "sdnn",
            "sdann",
            "rmssd",
            "nn50",
            "pnn50",
            "triangle_idx",
            "hfp",
            "lfp",
            "lf_hf"
        ):
            record[field] = parse_numeric_value(
                record.get(field)
            )

    return converted



def build_converted_activity_records(
    all_activity_records
):
    """
    Return an analysis-ready deep copy of Activity records.

    - Unit-bearing measurement values become numeric only.
    - Duration values become numeric total minutes.
    - Date remains unchanged.
    """

    converted = copy.deepcopy(
        all_activity_records
    )

    duration_fields = {
        "activity_time",
        "activity_data_activity_time",
        "intensity_high",
        "intensity_low",
        "intensity_activity_time"
    }

    numeric_fields = {
        "activity_burn",
        "total_steps",
        "activity_data_total_steps",
        "activity_data_activity_burn",
        "walking_distance",
        "total_burn",
        "average_heart_rate",
        "steps_max",
        "steps_lowest",
        "steps",
        "heart_rate_average",
        "heart_rate_max",
        "heart_rate_lowest"
    }

    for record in converted:

        for field in duration_fields:
            record[
                field
            ] = duration_to_minutes(
                record.get(
                    field
                )
            )

        for field in numeric_fields:
            record[
                field
            ] = parse_numeric_value(
                record.get(
                    field
                )
            )

    return converted



def build_converted_body_energy_records(
    all_body_energy_records
):
    """
    Return an analysis-ready deep copy of Body Energy records.

    Missing app markers remain blank/None; exposed numeric values
    become int/float.
    """

    converted = copy.deepcopy(
        all_body_energy_records
    )

    numeric_fields = (
        set(
            BODY_ENERGY_FIELDS
        )
        - {
            "date"
        }
    )

    for record in converted:
        for field in numeric_fields:
            record[field] = (
                parse_numeric_value(
                    record.get(
                        field
                    )
                )
            )

    return converted


def build_converted_heart_health_records(
    all_heart_health_records
):
    """
    Return an analysis-ready deep copy of Heart Health records.

    BPM suffixes and other simple unit-bearing numeric values are
    converted to numeric cells.
    """

    converted = copy.deepcopy(
        all_heart_health_records
    )

    numeric_fields = (
        set(
            HEART_HEALTH_FIELDS
        )
        - {
            "date"
        }
    )

    for record in converted:
        for field in numeric_fields:
            record[field] = (
                parse_numeric_value(
                    record.get(
                        field
                    )
                )
            )

    return converted


def build_daily_sleep_export_records(
    all_sleep_records
):
    """
    Convert session-level extraction records into the requested
    spreadsheet shape: one row per date.

    Priority for core metrics:
        Sleep Apnea
        Sleep tracking
        Nap

    This lets a conditional Sleep Apnea detail page contribute
    the extra ODI/SpO2 fields while normal dates continue to use
    the existing Sleep tracking values.
    """

    records_by_date = {}

    for record in all_sleep_records:
        records_by_date.setdefault(
            record["date"],
            []
        ).append(
            record
        )

    rows = []

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = (
            target_date.isoformat()
        )

        records = (
            records_by_date.get(
                date_text,
                []
            )
        )

        priority = {
            "sleep apnea": 0,
            "sleep tracking": 1,
            "nap": 2
        }

        ordered_records = sorted(
            records,
            key=lambda record:
                priority.get(
                    record.get(
                        "type",
                        ""
                    ).lower(),
                    99
                )
        )

        row = {
            field: None
            for field in SLEEP_TEMPLATE_FIELDS
        }

        row[
            "date"
        ] = date_text

        for field in (
            field
            for field in SLEEP_TEMPLATE_FIELDS
            if field
            not in {
                "date",
                "sleep_apnea_time_range",
                "nap_time_range"
            }
        ):
            for record in ordered_records:
                value = record.get(
                    field
                )

                if has_value(
                    value
                ):
                    row[
                        field
                    ] = value

                    break

        # Time ranges can come from any detail page on the day.
        row[
            "sleep_apnea_time_range"
        ] = combine_unique_text_values(
            ordered_records,
            "sleep_apnea_time_range"
        )

        row[
            "nap_time_range"
        ] = combine_unique_text_values(
            ordered_records,
            "nap_time_range"
        )

        rows.append(
            row
        )

    return rows


# ============================================================
# Excel Export - Priority 2 Two-Tab Structure
# ============================================================


def _style_section(
    worksheet,
    title_row,
    header_row,
    data_end_row,
    max_col,
    title
):
    """Apply consistent formatting to one BP/Sleep/HRV section."""

    title_fill = PatternFill(
        fill_type="solid",
        fgColor="D9EAF7"
    )

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="5B9BD5"
    )

    title_font = Font(
        color="000000",
        bold=True,
        size=13
    )

    header_font = Font(
        color="FFFFFF",
        bold=True,
        size=11
    )

    thin_side = Side(
        style="thin",
        color="B7B7B7"
    )

    border = Border(
        top=thin_side,
        bottom=thin_side,
        left=thin_side,
        right=thin_side
    )

    # Section title.
    if max_col > 1:
        worksheet.merge_cells(
            start_row=title_row,
            start_column=1,
            end_row=title_row,
            end_column=max_col
        )

    title_cell = worksheet.cell(
        row=title_row,
        column=1
    )

    title_cell.value = title
    title_cell.fill = title_fill
    title_cell.font = title_font
    title_cell.alignment = Alignment(
        horizontal="left",
        vertical="center"
    )

    worksheet.row_dimensions[
        title_row
    ].height = 24

    # Column headers.
    for cell in worksheet[
        header_row
    ][:max_col]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        cell.border = border

    worksheet.row_dimensions[
        header_row
    ].height = 52

    # Body cells.
    if data_end_row >= header_row + 1:
        for row in worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=data_end_row,
            min_col=1,
            max_col=max_col
        ):
            for cell in row:
                cell.border = border
                cell.alignment = Alignment(
                    vertical="center",
                    wrap_text=False
                )


def _write_dataframe_section(
    writer,
    sheet_name,
    startrow,
    section_title,
    dataframe
):
    """
    Write one dataframe into Original or Converted.

    startrow is zero-based, matching pandas.to_excel(startrow=...).
    Returns the zero-based row at which the next section can start.
    """

    # Row startrow is reserved for the section title.
    dataframe.to_excel(
        writer,
        sheet_name=sheet_name,
        index=False,
        startrow=startrow + 1
    )

    worksheet = writer.book[
        sheet_name
    ]

    title_row = startrow + 1
    header_row = startrow + 2
    max_col = max(
        len(dataframe.columns),
        1
    )

    data_end_row = (
        header_row
        + len(dataframe)
    )

    _style_section(
        worksheet,
        title_row,
        header_row,
        data_end_row,
        max_col,
        section_title
    )

    # One blank row between sections.
    return (
        startrow
        + len(dataframe)
        + 3
    )



def _write_activity_section(
    writer,
    sheet_name,
    startrow,
    dataframe,
    workout_summary_records=None,
    converted=False
):
    """
    Write Activity using the existing grouped-header layout and append
    Workouts horizontally after Heart Rate.

    Base columns:
        Date
        Activity
        Activity Data
        Activity Intensity
        Steps
        Heart Rate

    Workout columns:
        each workout occupies five columns:
            Time Range
            Workout Time
            Activity Burn
            Total Steps
            Avg HR

    At least three workout slots are always shown to match the supplied
    template. If any date has more than three workouts, extra five-column
    blocks are added automatically.
    """

    if workout_summary_records is None:
        workout_summary_records = []

    dataframe.to_excel(
        writer,
        sheet_name=sheet_name,
        index=False,
        startrow=startrow + 1
    )

    worksheet = writer.book[
        sheet_name
    ]

    group_row = (
        startrow + 1
    )

    header_row = (
        startrow + 2
    )

    data_end_row = (
        header_row
        + len(dataframe)
    )

    # --------------------------------------------------------
    # Workout records grouped by date.
    # --------------------------------------------------------

    workouts_by_date = {}

    for record in workout_summary_records:
        date_text = str(
            record.get(
                "date"
            )
            or ""
        )

        workouts_by_date.setdefault(
            date_text,
            []
        ).append(
            record
        )

    for records in workouts_by_date.values():
        records.sort(
            key=lambda item:
                item.get(
                    "workout_index"
                )
                or 9999
        )

    max_found_workouts = max(
        (
            len(records)
            for records in workouts_by_date.values()
        ),
        default=0
    )

    workout_slots = max(
        3,
        max_found_workouts
    )

    workout_start_col = 20

    max_col = (
        19
        + workout_slots * 5
    )

    # --------------------------------------------------------
    # Grouped top row - existing Activity groups.
    # --------------------------------------------------------

    worksheet.merge_cells(
        start_row=group_row,
        start_column=1,
        end_row=header_row,
        end_column=1
    )

    worksheet.cell(
        row=group_row,
        column=1
    ).value = "Date"

    groups = [
        (
            2,
            4,
            "Activity"
        ),
        (
            5,
            10,
            "Activity Data"
        ),
        (
            11,
            13,
            "Activity Intensity"
        ),
        (
            14,
            16,
            "Steps"
        ),
        (
            17,
            19,
            "Heart Rate"
        )
    ]

    for (
        start_col,
        end_col,
        title
    ) in groups:

        worksheet.merge_cells(
            start_row=group_row,
            start_column=start_col,
            end_row=group_row,
            end_column=end_col
        )

        worksheet.cell(
            row=group_row,
            column=start_col
        ).value = title

    # --------------------------------------------------------
    # Workout grouped headers.
    # --------------------------------------------------------

    if converted:
        workout_headers = [
            "Time Range",
            "Workout Time (minutes)",
            "Activity Burn (kcal)",
            "Total Steps (count)",
            "Avg HR (BPM)"
        ]
    else:
        workout_headers = [
            "Time Range",
            "Workout Time",
            "Activity Burn",
            "Total Steps",
            "Avg HR"
        ]

    for slot in range(
        workout_slots
    ):
        block_start = (
            workout_start_col
            + slot * 5
        )

        block_end = (
            block_start
            + 4
        )

        worksheet.merge_cells(
            start_row=group_row,
            start_column=block_start,
            end_row=group_row,
            end_column=block_end
        )

        worksheet.cell(
            row=group_row,
            column=block_start
        ).value = (
            "Workouts - Autodetected"
        )

        for offset, header in enumerate(
            workout_headers
        ):
            worksheet.cell(
                row=header_row,
                column=block_start + offset
            ).value = header

    # --------------------------------------------------------
    # Workout values - one Activity row per date, workouts expand right.
    # --------------------------------------------------------

    for row_offset, (_, activity_row) in enumerate(
        dataframe.iterrows(),
        start=header_row + 1
    ):
        date_text = str(
            activity_row.get(
                "Date",
                ""
            )
            or ""
        )

        day_workouts = workouts_by_date.get(
            date_text,
            []
        )

        for slot, workout in enumerate(
            day_workouts[:workout_slots]
        ):
            block_start = (
                workout_start_col
                + slot * 5
            )

            time_range = workout.get(
                "time_range"
            )

            workout_time = workout.get(
                "workout_time"
            )

            activity_burn = workout.get(
                "activity_burn"
            )

            total_steps = workout.get(
                "total_steps"
            )

            avg_hr = workout.get(
                "avg_hr"
            )

            if converted:
                workout_time = duration_to_minutes(
                    workout_time
                )

                activity_burn = parse_numeric_value(
                    activity_burn
                )

                total_steps = parse_numeric_value(
                    total_steps
                )

                avg_hr = parse_numeric_value(
                    avg_hr
                )

            values = [
                time_range,
                workout_time,
                activity_burn,
                total_steps,
                avg_hr
            ]

            for offset, value in enumerate(
                values
            ):
                worksheet.cell(
                    row=row_offset,
                    column=block_start + offset
                ).value = value

    # --------------------------------------------------------
    # Styling.
    # --------------------------------------------------------

    group_fill = PatternFill(
        fill_type="solid",
        fgColor="FFFFFF"
    )

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="5B9BD5"
    )

    group_font = Font(
        color="000000",
        bold=False,
        size=12
    )

    header_font = Font(
        color="FFFFFF",
        bold=True,
        size=11
    )

    group_side = Side(
        style="medium",
        color="000000"
    )

    thin_side = Side(
        style="thin",
        color="B7B7B7"
    )

    group_border = Border(
        top=group_side,
        bottom=group_side,
        left=group_side,
        right=group_side
    )

    body_border = Border(
        top=thin_side,
        bottom=thin_side,
        left=thin_side,
        right=thin_side
    )

    group_anchors = [
        1,
        2,
        5,
        11,
        14,
        17
    ] + [
        workout_start_col
        + slot * 5
        for slot in range(
            workout_slots
        )
    ]

    for column in group_anchors:
        cell = worksheet.cell(
            row=group_row,
            column=column
        )

        cell.fill = group_fill
        cell.font = group_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )
        cell.border = group_border

    # Blue second-level headers. Column A is merged with Date.
    for column in range(
        2,
        max_col + 1
    ):
        cell = worksheet.cell(
            row=header_row,
            column=column
        )

        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        cell.border = body_border

    worksheet.row_dimensions[
        group_row
    ].height = 24

    worksheet.row_dimensions[
        header_row
    ].height = 52

    # Body style.
    if data_end_row >= header_row + 1:
        for row in worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=data_end_row,
            min_col=1,
            max_col=max_col
        ):
            for cell in row:
                cell.border = body_border
                cell.alignment = Alignment(
                    vertical="center",
                    wrap_text=False
                )

    # One blank row after Activity + Workouts.
    return (
        startrow
        + len(dataframe)
        + 4
    )


def _autofit_two_tab_workbook(workbook):
    """Readable but bounded column widths for all output worksheets."""

    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A3"

        for (
            column_index,
            column_cells
        ) in enumerate(
            worksheet.columns,
            start=1
        ):
            max_length = 0

            for cell in column_cells:
                if cell.value is None:
                    continue

                max_length = max(
                    max_length,
                    len(str(cell.value))
                )

            column_letter = get_column_letter(
                column_index
            )

            worksheet.column_dimensions[
                column_letter
            ].width = min(
                max(max_length + 2, 10),
                28
            )


def export_to_excel(
    all_bp_records,
    all_sleep_records,
    all_hrv_records,
    all_activity_records,
    all_workout_summary_records,
    all_workout_detail_records,
    all_body_energy_records,
    all_heart_health_records,
    daily_counts
):
    """
    Priority 2 implementation.

    The extraction is run once. This function creates three worksheets:

        Original       - raw app values
        Converted      - analysis-ready numeric copy
        Workout Detail - one row per individual workout

    Workout summaries are appended horizontally to the Activity table in
    Original and Converted.
    """

    # ========================================================
    # 1. Build ORIGINAL datasets without conversion
    # ========================================================

    # ------------------------------
    # BP Original
    # ------------------------------

    bp_fields = [
        "date",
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

    bp_export_records = copy.deepcopy(
        all_bp_records
    )

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        counts = daily_counts.get(
            date_text,
            {
                "forecast": 0,
                "calibration": 0,
                "nap": 0,
                "sleep_tracking": 0,
                "sleep_apnea": 0,
                "sleep_detail": 0,
                "hrv": 0
            }
        )

        if counts["forecast"] == 0:
            empty_record = {
                field: ""
                for field in bp_fields
            }

            empty_record["date"] = date_text

            bp_export_records.append(
                empty_record
            )

    bp_original_df = pd.DataFrame(
        bp_export_records,
        columns=bp_fields
    )

    if not bp_original_df.empty:
        bp_original_df = bp_original_df.sort_values(
            by=[
                "date",
                "sbp_measurement_time"
            ]
        )

    bp_original_df = bp_original_df.rename(
        columns={
            "date":
                "Date",

            "sbp":
                "SBP mmHg",

            "sbp_measurement_time":
                "Measurement Time",

            "sbp_last_calibration_datetime":
                "Last calibration Date time",

            "dbp":
                "DBP mmHg",

            "dbp_measurement_time":
                "Measurement Time",

            "dbp_last_calibration_datetime":
                "Last calibration Date time",

            "recent_calibration_before":
                "Before",

            "recent_calibration_after":
                "After",

            "recent_calibration_datetime":
                "Date Time"
        }
    )

    # ------------------------------
    # Sleep Original
    # ------------------------------

    sleep_original_records = (
        build_daily_sleep_export_records(
            all_sleep_records
        )
    )

    sleep_original_df = pd.DataFrame(
        sleep_original_records,
        columns=SLEEP_TEMPLATE_FIELDS
    )

    if not sleep_original_df.empty:
        sleep_original_df = (
            sleep_original_df.sort_values(
                by=["date"]
            )
        )

    sleep_original_rename = {
        "date":
            "Date",

        "sdnn":
            "SDNN",

        "odi":
            "ODI",

        "summary_avg_hr":
            "Avg HR",

        "avg_spo2":
            "Avg SpO2",

        "sleep_duration_time":
            "Sleep Duration Time",

        "still_needed_time":
            "Still Needed Time",

        "sleep_apnea_time_range":
            "Sleep Apnea Time Range",

        "nap_time_range":
            "Nap Time Range",

        "time_asleep":
            "Time asleep",

        "awake_duration":
            "Awake Time",

        "rem_duration":
            "REM Time",

        "light_duration":
            "Light Time",

        "deep_duration":
            "Deep Time",

        "awake_percent":
            "Awake Percent",

        "rem_percent":
            "REM Percent",

        "light_percent":
            "Light Percent",

        "deep_percent":
            "Deep Percent",

        "spo2_lt95_time":
            "<95% Time",

        "spo2_lt90_time":
            "<90% Time",

        "spo2_lt85_time":
            "<85% Time",

        "spo2_lt80_time":
            "<80% Time",

        "spo2_lt70_time":
            "<70% Time",

        "spo2_lt60_time":
            "<60% Time",

        "spo2_lt95_percent":
            "<95% Percent",

        "spo2_lt90_percent":
            "<90% Percent",

        "spo2_lt85_percent":
            "<85% Percent",

        "spo2_lt80_percent":
            "<80% Percent",

        "spo2_lt70_percent":
            "<70% Percent",

        "spo2_lt60_percent":
            "<60% Percent",

        "spo2_below_90_total_duration":
            (
                "Total duration of blood oxygen "
                "less than 90%"
            ),

        "odi_lt95_frequency":
            "SpO2 <95% Frequency",

        "odi_lt90_frequency":
            "SpO2 <90% Frequency",

        "odi_lt85_frequency":
            "SpO2 <85% Frequency",

        "odi_lt80_frequency":
            "SpO2 <80% Frequency",

        "odi_lt70_frequency":
            "SpO2 <70% Frequency",

        "odi_lt60_frequency":
            "SpO2 <60% Frequency",

        "odi_lt95_percent":
            "SpO2 <95% Percent",

        "odi_lt90_percent":
            "SpO2 <90% Percent",

        "odi_lt85_percent":
            "SpO2 <85% Percent",

        "odi_lt80_percent":
            "SpO2 <80% Percent",

        "odi_lt70_percent":
            "SpO2 <70% Percent",

        "odi_lt60_percent":
            "SpO2 <60% Percent",

        "apnea_counts":
            "Apnea counts (times)",

        "hr_avg":
            "HR Average",

        "hr_max":
            "HR Max",

        "hr_lowest":
            "HR Lowest",

        "resp_avg":
            "RR Average",

        "resp_max":
            "RR Max",

        "resp_lowest":
            "RR Lowest",

        "skin_temp_avg":
            "SS Average",

        "skin_temp_max":
            "SS Max",

        "skin_temp_lowest":
            "SS Lowest"
    }

    sleep_original_df = (
        sleep_original_df.rename(
            columns=sleep_original_rename
        )
    )

    # ------------------------------
    # HRV Original
    # ------------------------------

    hrv_fields = [
        "date",
        "analyze_heartbeat_count",
        "average_heart_rate",
        "maximum_rr_interval",
        "slowest_heart_rate",
        "fastest_heart_rate",
        "sdnn",
        "sdann",
        "rmssd",
        "nn50",
        "pnn50",
        "triangle_idx",
        "hfp",
        "lfp",
        "lf_hf"
    ]

    hrv_original_df = pd.DataFrame(
        copy.deepcopy(
            all_hrv_records
        ),
        columns=hrv_fields
    )

    if not hrv_original_df.empty:
        hrv_original_df = (
            hrv_original_df.sort_values(
                by=["date"]
            )
        )

    hrv_original_rename = {
        "date":
            "Date",

        "analyze_heartbeat_count":
            "Average heart beat count",

        "average_heart_rate":
            "Average heart rate",

        "maximum_rr_interval":
            "Maximum RR interval",

        "slowest_heart_rate":
            "Slowest heart rate",

        "fastest_heart_rate":
            "Fastest heart rate",

        "sdnn":
            "SDNN",

        "sdann":
            "SDANN",

        "rmssd":
            "RMSSD",

        "nn50":
            "NN50",

        "pnn50":
            "PNN50",

        "triangle_idx":
            "TriangleIdx",

        "hfp":
            "HFP",

        "lfp":
            "LFP",

        "lf_hf":
            "LF/HF"
    }

    hrv_original_df = (
        hrv_original_df.rename(
            columns=hrv_original_rename
        )
    )

    # ------------------------------
    # Activity Original
    # ------------------------------

    activity_export_records = copy.deepcopy(
        all_activity_records
    )

    existing_activity_dates = {
        record.get(
            "date"
        )
        for record in activity_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if date_text not in existing_activity_dates:
            activity_export_records.append(
                empty_activity_record(
                    target_date,
                    status="No Data"
                )
            )

    activity_original_df = pd.DataFrame(
        activity_export_records,
        columns=ACTIVITY_TEMPLATE_FIELDS
    )

    if not activity_original_df.empty:
        activity_original_df = (
            activity_original_df.sort_values(
                by=["date"]
            )
        )

    activity_original_df = (
        activity_original_df.rename(
            columns={
                "date":
                    "Date",

                # Activity
                "activity_burn":
                    "Activity burn",

                "total_steps":
                    "Total Steps",

                "activity_time":
                    "Activity time",

                # Activity Data
                "activity_data_total_steps":
                    "Total Steps",

                "activity_data_activity_burn":
                    "Activity burn",

                "walking_distance":
                    "walking distance",

                "total_burn":
                    "total burn",

                "activity_data_activity_time":
                    "activity time",

                "average_heart_rate":
                    "average heart rate",

                # Activity Intensity
                "intensity_high":
                    "Intensity high",

                "intensity_low":
                    "Intensity low",

                "intensity_activity_time":
                    "activity time",

                # Steps
                "steps_max":
                    "max",

                "steps_lowest":
                    "lowest",

                "steps":
                    "steps",

                # Heart Rate
                "heart_rate_average":
                    "average",

                "heart_rate_max":
                    "max",

                "heart_rate_lowest":
                    "lowest"
            }
        )
    )


    # ------------------------------
    # Body Energy Original
    # ------------------------------

    body_energy_export_records = (
        copy.deepcopy(
            all_body_energy_records
        )
    )

    existing_body_energy_dates = {
        record.get(
            "date"
        )
        for record in body_energy_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if (
            date_text
            not in existing_body_energy_dates
        ):
            body_energy_export_records.append(
                empty_body_energy_record(
                    target_date,
                    status="No Data"
                )
            )

    body_energy_original_df = pd.DataFrame(
        body_energy_export_records,
        columns=BODY_ENERGY_FIELDS
    )

    if not body_energy_original_df.empty:
        body_energy_original_df = (
            body_energy_original_df.sort_values(
                by=["date"]
            )
        )

    body_energy_original_df = (
        body_energy_original_df.rename(
            columns={
                "date":
                    "Date",

                "body_energy":
                    "Body Energy",

                "maximum":
                    "Maximum",

                "minimum":
                    "Minimum",

                "restored":
                    "Restored",

                "expended":
                    "Expended",

                "max_mental_stress":
                    "Max mental stress",

                "mean_mental_stress":
                    "Mean mental stress",

                "max_physical_stress":
                    "Max physical stress",

                "mean_physical_stress":
                    "Mean physical stress"
            }
        )
    )

    # ------------------------------
    # Heart Health Predictions Original
    # ------------------------------

    heart_health_export_records = (
        copy.deepcopy(
            all_heart_health_records
        )
    )

    existing_heart_health_dates = {
        record.get(
            "date"
        )
        for record in heart_health_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if (
            date_text
            not in existing_heart_health_dates
        ):
            heart_health_export_records.append(
                empty_heart_health_record(
                    target_date,
                    status="No Data"
                )
            )

    heart_health_original_df = pd.DataFrame(
        heart_health_export_records,
        columns=HEART_HEALTH_FIELDS
    )

    if not heart_health_original_df.empty:
        heart_health_original_df = (
            heart_health_original_df.sort_values(
                by=["date"]
            )
        )

    heart_health_original_df = (
        heart_health_original_df.rename(
            columns={
                "date":
                    "Date",

                "heart_health_prediction":
                    "Heart Health Prediction",

                "avg_hr":
                    "Avg HR",

                "max_hr":
                    "Max HR",

                "rest_hr":
                    "Rest HR",

                "avg_hr_active":
                    "Avg HR(active)"
            }
        )
    )

    # ========================================================
    # 2. Build CONVERTED datasets from separate copies
    # ========================================================

    # ------------------------------
    # BP Converted
    # ------------------------------

    bp_converted_records = (
        build_converted_bp_records(
            bp_export_records
        )
    )

    bp_converted_fields = [
        "date",
        "sbp",
        "sbp_measurement_time",
        "sbp_last_calibration_datetime",
        "dbp",
        "dbp_measurement_time",
        "dbp_last_calibration_datetime",
        "before_sbp",
        "before_dbp",
        "after_sbp",
        "after_dbp",
        "recent_calibration_datetime"
    ]

    bp_converted_df = pd.DataFrame(
        bp_converted_records,
        columns=bp_converted_fields
    )

    if not bp_converted_df.empty:
        bp_converted_df = (
            bp_converted_df.sort_values(
                by=[
                    "date",
                    "sbp_measurement_time"
                ]
            )
        )

    bp_converted_df = bp_converted_df.rename(
        columns={
            "date":
                "Date",

            "sbp":
                "SBP (mmHg)",

            "sbp_measurement_time":
                "Measurement Time",

            "sbp_last_calibration_datetime":
                "Last calibration Date time",

            "dbp":
                "DBP (mmHg)",

            "dbp_measurement_time":
                "Measurement Time",

            "dbp_last_calibration_datetime":
                "Last calibration Date time",

            "before_sbp":
                "Before SBP (mmHg)",

            "before_dbp":
                "Before DBP (mmHg)",

            "after_sbp":
                "After SBP (mmHg)",

            "after_dbp":
                "After DBP (mmHg)",

            "recent_calibration_datetime":
                "Date Time"
        }
    )

    # ------------------------------
    # Sleep Converted
    # ------------------------------

    sleep_converted_records = (
        convert_sleep_rows_for_analysis(
            sleep_original_records
        )
    )

    sleep_converted_df = pd.DataFrame(
        sleep_converted_records,
        columns=SLEEP_TEMPLATE_FIELDS
    )

    if not sleep_converted_df.empty:
        sleep_converted_df = (
            sleep_converted_df.sort_values(
                by=["date"]
            )
        )

    sleep_converted_rename = {
        "date":
            "Date",

        "sdnn":
            "SDNN (ms)",

        "odi":
            "ODI (events/hour)",

        "summary_avg_hr":
            "Avg HR (BPM)",

        "avg_spo2":
            "Avg SpO2 (%)",

        "sleep_duration_time":
            "Sleep Duration Time (minutes)",

        "still_needed_time":
            "Still Needed Time (minutes)",

        "sleep_apnea_time_range":
            "Sleep Apnea Time Range",

        "nap_time_range":
            "Nap Time Range",

        "time_asleep":
            "Time asleep (minutes)",

        "awake_duration":
            "Awake Time (minutes)",

        "rem_duration":
            "REM Time (minutes)",

        "light_duration":
            "Light Time (minutes)",

        "deep_duration":
            "Deep Time (minutes)",

        "awake_percent":
            "Awake Percent (%)",

        "rem_percent":
            "REM Percent (%)",

        "light_percent":
            "Light Percent (%)",

        "deep_percent":
            "Deep Percent (%)",

        "spo2_lt95_time":
            "<95% Time (minutes)",

        "spo2_lt90_time":
            "<90% Time (minutes)",

        "spo2_lt85_time":
            "<85% Time (minutes)",

        "spo2_lt80_time":
            "<80% Time (minutes)",

        "spo2_lt70_time":
            "<70% Time (minutes)",

        "spo2_lt60_time":
            "<60% Time (minutes)",

        "spo2_lt95_percent":
            "<95% Percent (%)",

        "spo2_lt90_percent":
            "<90% Percent (%)",

        "spo2_lt85_percent":
            "<85% Percent (%)",

        "spo2_lt80_percent":
            "<80% Percent (%)",

        "spo2_lt70_percent":
            "<70% Percent (%)",

        "spo2_lt60_percent":
            "<60% Percent (%)",

        "spo2_below_90_total_duration":
            (
                "Total duration of blood oxygen "
                "less than 90% (minutes)"
            ),

        "odi_lt95_frequency":
            "SpO2 <95% Frequency (times)",

        "odi_lt90_frequency":
            "SpO2 <90% Frequency (times)",

        "odi_lt85_frequency":
            "SpO2 <85% Frequency (times)",

        "odi_lt80_frequency":
            "SpO2 <80% Frequency (times)",

        "odi_lt70_frequency":
            "SpO2 <70% Frequency (times)",

        "odi_lt60_frequency":
            "SpO2 <60% Frequency (times)",

        "odi_lt95_percent":
            "SpO2 <95% Percent (%)",

        "odi_lt90_percent":
            "SpO2 <90% Percent (%)",

        "odi_lt85_percent":
            "SpO2 <85% Percent (%)",

        "odi_lt80_percent":
            "SpO2 <80% Percent (%)",

        "odi_lt70_percent":
            "SpO2 <70% Percent (%)",

        "odi_lt60_percent":
            "SpO2 <60% Percent (%)",

        "apnea_counts":
            "Apnea counts (times)",

        "hr_avg":
            "HR Average (BPM)",

        "hr_max":
            "HR Max (BPM)",

        "hr_lowest":
            "HR Lowest (BPM)",

        "resp_avg":
            "RR Average (brpm)",

        "resp_max":
            "RR Max (brpm)",

        "resp_lowest":
            "RR Lowest (brpm)",

        "skin_temp_avg":
            "SS Average (°F)",

        "skin_temp_max":
            "SS Max (°F)",

        "skin_temp_lowest":
            "SS Lowest (°F)"
    }

    sleep_converted_df = (
        sleep_converted_df.rename(
            columns=sleep_converted_rename
        )
    )

    # ------------------------------
    # HRV Converted
    # ------------------------------

    hrv_converted_records = (
        build_converted_hrv_records(
            all_hrv_records
        )
    )

    hrv_converted_df = pd.DataFrame(
        hrv_converted_records,
        columns=hrv_fields
    )

    if not hrv_converted_df.empty:
        hrv_converted_df = (
            hrv_converted_df.sort_values(
                by=["date"]
            )
        )

    hrv_converted_df = hrv_converted_df.rename(
        columns={
            "date":
                "Date",

            "analyze_heartbeat_count":
                "Average heart beat count",

            "average_heart_rate":
                "Average heart rate (BPM)",

            "maximum_rr_interval":
                "Maximum RR interval (ms)",

            "slowest_heart_rate":
                "Slowest heart rate (BPM)",

            "fastest_heart_rate":
                "Fastest heart rate (BPM)",

            "sdnn":
                "SDNN (ms)",

            "sdann":
                "SDANN (ms)",

            "rmssd":
                "RMSSD (ms)",

            "nn50":
                "NN50 (count)",

            "pnn50":
                "PNN50 (%)",

            "triangle_idx":
                "TriangleIdx",

            "hfp":
                "HFP (ms²)",

            "lfp":
                "LFP (ms²)",

            "lf_hf":
                "LF/HF ratio"
        }
    )

    # ------------------------------
    # Activity Converted
    # ------------------------------

    activity_converted_records = (
        build_converted_activity_records(
            activity_export_records
        )
    )

    activity_converted_df = pd.DataFrame(
        activity_converted_records,
        columns=ACTIVITY_TEMPLATE_FIELDS
    )

    if not activity_converted_df.empty:
        activity_converted_df = (
            activity_converted_df.sort_values(
                by=["date"]
            )
        )

    activity_converted_df = (
        activity_converted_df.rename(
            columns={
                "date":
                    "Date",

                # Activity
                "activity_burn":
                    "Activity burn (kcal)",

                "total_steps":
                    "Total Steps (count)",

                "activity_time":
                    "Activity time (minutes)",

                # Activity Data
                "activity_data_total_steps":
                    "Total Steps (count)",

                "activity_data_activity_burn":
                    "Activity burn (kcal)",

                "walking_distance":
                    "walking distance (miles)",

                "total_burn":
                    "total burn (kcal)",

                "activity_data_activity_time":
                    "activity time (minutes)",

                "average_heart_rate":
                    "average heart rate (BPM)",

                # Activity Intensity
                "intensity_high":
                    "Intensity high (minutes)",

                "intensity_low":
                    "Intensity low (minutes)",

                "intensity_activity_time":
                    "activity time (minutes)",

                # Steps
                "steps_max":
                    "max (steps)",

                "steps_lowest":
                    "lowest (steps)",

                "steps":
                    "steps (count)",

                # Heart Rate
                "heart_rate_average":
                    "average (BPM)",

                "heart_rate_max":
                    "max (BPM)",

                "heart_rate_lowest":
                    "lowest (BPM)"
            }
        )
    )


    # ------------------------------
    # Body Energy Converted
    # ------------------------------

    body_energy_converted_records = (
        build_converted_body_energy_records(
            body_energy_export_records
        )
    )

    body_energy_converted_df = pd.DataFrame(
        body_energy_converted_records,
        columns=BODY_ENERGY_FIELDS
    )

    if not body_energy_converted_df.empty:
        body_energy_converted_df = (
            body_energy_converted_df.sort_values(
                by=["date"]
            )
        )

    body_energy_converted_df = (
        body_energy_converted_df.rename(
            columns={
                "date":
                    "Date",

                "body_energy":
                    "Body Energy",

                "maximum":
                    "Maximum",

                "minimum":
                    "Minimum",

                "restored":
                    "Restored",

                "expended":
                    "Expended",

                "max_mental_stress":
                    "Max mental stress",

                "mean_mental_stress":
                    "Mean mental stress",

                "max_physical_stress":
                    "Max physical stress",

                "mean_physical_stress":
                    "Mean physical stress"
            }
        )
    )

    # ------------------------------
    # Heart Health Predictions Converted
    # ------------------------------

    heart_health_converted_records = (
        build_converted_heart_health_records(
            heart_health_export_records
        )
    )

    heart_health_converted_df = pd.DataFrame(
        heart_health_converted_records,
        columns=HEART_HEALTH_FIELDS
    )

    if not heart_health_converted_df.empty:
        heart_health_converted_df = (
            heart_health_converted_df.sort_values(
                by=["date"]
            )
        )

    heart_health_converted_df = (
        heart_health_converted_df.rename(
            columns={
                "date":
                    "Date",

                "heart_health_prediction":
                    "Heart Health Prediction",

                "avg_hr":
                    "Avg HR (BPM)",

                "max_hr":
                    "Max HR (BPM)",

                "rest_hr":
                    "Rest HR (BPM)",

                "avg_hr_active":
                    "Avg HR(active) (BPM)"
            }
        )
    )

    # ========================================================
    # Workout Detail worksheet - one row per workout
    # ========================================================

    workout_detail_export_records = copy.deepcopy(
        all_workout_detail_records
    )

    workout_detail_export_records.sort(
        key=lambda record: (
            record.get(
                "date"
            )
            or "",

            record.get(
                "workout_index"
            )
            or 9999
        )
    )

    workout_detail_df = pd.DataFrame(
        workout_detail_export_records,
        columns=WORKOUT_DETAIL_FIELDS
    )

    workout_detail_df = (
        workout_detail_df.rename(
            columns={
                "date_time":
                    "Date/time",

                "total_workout_time":
                    "Total Workout Time",

                "average_hr":
                    "Average HR",

                "activity_burn":
                    "Activity Burn",

                "max_hr":
                    "Max Hr",

                "steps":
                    "Steps",

                "cadence":
                    "Cadence",

                "hr_avg":
                    "HR Avg",

                "hr_max":
                    "HR Max",

                "hr_lowest":
                    "HR Lowest",

                "steps_max":
                    "Steps Max",

                "steps_lowest":
                    "Steps Lowest",

                "steps_total":
                    "Steps Total",

                "intensity_high":
                    "Intensity High",

                "intensity_low":
                    "Intensity Low",

                "intensity_activity":
                    "Intensity Activity"
            }
        )
    )

    # ========================================================
    # 3. Write THREE worksheets
    # ========================================================

    with pd.ExcelWriter(
        OUTPUT_FILE,
        engine="openpyxl"
    ) as writer:
        original_startrow = 0

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "BP",
                bp_original_df
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "Sleep",
                sleep_original_df
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "HRV",
                hrv_original_df
            )
        )

        original_startrow = (
            _write_activity_section(
                writer,
                "Original",
                original_startrow,
                activity_original_df,
                all_workout_summary_records,
                converted=False
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "Body Energy",
                body_energy_original_df
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "Heart Health Predictions",
                heart_health_original_df
            )
        )

        converted_startrow = 0

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "BP",
                bp_converted_df
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "Sleep",
                sleep_converted_df
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "HRV",
                hrv_converted_df
            )
        )

        converted_startrow = (
            _write_activity_section(
                writer,
                "Converted",
                converted_startrow,
                activity_converted_df,
                all_workout_summary_records,
                converted=True
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "Body Energy",
                body_energy_converted_df
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "Heart Health Predictions",
                heart_health_converted_df
            )
        )

        _write_dataframe_section(
            writer,
            "Workout Detail",
            0,
            "Workout Detail",
            workout_detail_df
        )

        _autofit_two_tab_workbook(
            writer.book
        )

    print("\n" + "=" * 70)
    print(
        "Excel exported successfully."
    )
    print(
        f"File: {OUTPUT_FILE}"
    )
    print(
        "Worksheets: Original, Converted, Workout Detail"
    )
    print("=" * 70)


# ============================================================
# Main
# ============================================================

def main():
    driver = None

    all_bp_records = []
    all_sleep_records = []
    all_hrv_records = []
    all_activity_records = []
    all_workout_summary_records = []
    all_workout_detail_records = []
    all_body_energy_records = []
    all_heart_health_records = []

    daily_counts = {}

    try:
        driver = create_driver()

        wait = WebDriverWait(
            driver,
            20
        )

        time.sleep(3)

        open_daily_flow(
            driver
        )

        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n\n")
            print("#" * 70)

            print(
                f"PROCESSING DATE: "
                f"{target_date.isoformat()}"
            )

            print("#" * 70)

            open_calendar(
                driver,
                wait
            )

            select_date(
                driver,
                wait,
                target_date
            )

            (
                day_bp_records,
                day_sleep_records
            ) = extract_all_daily_records(
                driver,
                target_date
            )

            counts = count_day_records(
                day_bp_records,
                day_sleep_records
            )

            daily_counts[
                target_date.isoformat()
            ] = counts

            all_bp_records.extend(
                day_bp_records
            )

            all_sleep_records.extend(
                day_sleep_records
            )

            print_day_results(
                target_date,
                day_bp_records,
                day_sleep_records
            )

            time.sleep(1)

        all_bp_records = (
            deduplicate_bp_records(
                all_bp_records
            )
        )

        all_sleep_records = (
            deduplicate_sleep_records(
                all_sleep_records
            )
        )

        # ----------------------------------------------------
        # Phase 2: HRV
        # ----------------------------------------------------

        try:
            all_hrv_records = (
                extract_all_hrv_records(
                    driver,
                    wait
                )
            )

        except Exception as hrv_error:
            print("\nHRV PHASE ERROR:")
            print(hrv_error)

            all_hrv_records = (
                build_hrv_error_records(
                    hrv_error
                )
            )

            try:
                driver.save_screenshot(
                    "debug_hrv_phase.png"
                )

                with open(
                    "debug_hrv_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "HRV debug files saved:"
                )
                print(
                    "  debug_hrv_phase.png"
                )
                print(
                    "  debug_hrv_phase.xml"
                )

            except Exception:
                pass

        # Add HRV status to daily summary counts.
        for record in all_hrv_records:
            date_text = record[
                "date"
            ]

            if date_text not in daily_counts:
                daily_counts[
                    date_text
                ] = {
                    "forecast": 0,
                    "calibration": 0,
                    "nap": 0,
                    "sleep_tracking": 0,
                    "sleep_apnea": 0,
                    "sleep_detail": 0,
                    "hrv": 0
                }

            daily_counts[
                date_text
            ][
                "hrv"
            ] = (
                1
                if record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
                else
                0
            )

        # ----------------------------------------------------
        # Phase 3: Activity
        # ----------------------------------------------------

        try:
            (
                all_activity_records,
                all_workout_summary_records,
                all_workout_detail_records
            ) = extract_all_activity_records(
                driver,
                wait
            )

        except Exception as activity_error:
            print("\nACTIVITY PHASE ERROR:")
            print(activity_error)

            all_activity_records = (
                build_activity_error_records(
                    activity_error
                )
            )

            all_workout_summary_records = []
            all_workout_detail_records = []

            try:
                driver.save_screenshot(
                    "debug_activity_phase.png"
                )

                with open(
                    "debug_activity_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "Activity debug files saved:"
                )
                print(
                    "  debug_activity_phase.png"
                )
                print(
                    "  debug_activity_phase.xml"
                )

            except Exception:
                pass

        # Add Activity status to daily counts.
        for record in all_activity_records:
            date_text = record[
                "date"
            ]

            if date_text not in daily_counts:
                daily_counts[
                    date_text
                ] = {
                    "forecast": 0,
                    "calibration": 0,
                    "nap": 0,
                    "sleep_tracking": 0,
                    "sleep_apnea": 0,
                    "sleep_detail": 0,
                    "hrv": 0
                }

            daily_counts[
                date_text
            ][
                "activity"
            ] = (
                1
                if record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
                else
                0
            )


        # ----------------------------------------------------
        # Phase 4: Insight
        # Body Energy + Heart Health Predictions
        # ----------------------------------------------------

        try:
            (
                all_body_energy_records,
                all_heart_health_records
            ) = extract_all_insight_records(
                driver,
                wait
            )

        except Exception as insight_error:
            print("\nINSIGHT PHASE ERROR:")
            print(insight_error)

            all_body_energy_records = (
                build_body_energy_error_records(
                    insight_error
                )
            )

            all_heart_health_records = (
                build_heart_health_error_records(
                    insight_error
                )
            )

            try:
                driver.save_screenshot(
                    "debug_insight_phase.png"
                )

                with open(
                    "debug_insight_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "Insight debug files saved:"
                )

                print(
                    "  debug_insight_phase.png"
                )

                print(
                    "  debug_insight_phase.xml"
                )

            except Exception:
                pass

        total_body_energy_records = sum(
            1
            for record in all_body_energy_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_heart_health_records = sum(
            1
            for record in all_heart_health_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_forecasts = sum(
            1
            for record in all_bp_records
            if (
                record["type"]
                == "BP Forecast"
            )
        )

        total_naps = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "nap"
            )
        )

        total_sleep_tracking = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "sleep tracking"
            )
        )

        total_sleep_apnea = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "sleep apnea"
            )
        )

        total_sleep_details = sum(
            1
            for record in all_sleep_records
            if (
                record.get(
                    "detail_status"
                )
                == "Extracted"
            )
        )

        total_hrv_records = sum(
            1
            for record in all_hrv_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_activity_records = sum(
            1
            for record in all_activity_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_workout_records = len(
            all_workout_summary_records
        )

        total_workout_details = sum(
            1
            for record in all_workout_detail_records
            if record.get(
                "status"
            ) in {
                "Extracted",
                "Partial"
            }
        )

        print("\n")
        print("=" * 70)
        print(
            "BATCH EXTRACTION COMPLETE"
        )
        print("=" * 70)

        print(
            f"Date range: "
            f"{START_DATE.isoformat()} "
            f"to "
            f"{END_DATE.isoformat()}"
        )

        print(
            f"Total BP Forecasts: "
            f"{total_forecasts}"
        )

        print(
            f"Total Naps: "
            f"{total_naps}"
        )

        print(
            f"Total Sleep Tracking records: "
            f"{total_sleep_tracking}"
        )

        print(
            f"Total Sleep Apnea records: "
            f"{total_sleep_apnea}"
        )

        print(
            f"Total Sleep Details extracted: "
            f"{total_sleep_details}"
        )

        print(
            f"Total HRV records extracted: "
            f"{total_hrv_records}"
        )

        print(
            f"Total Activity records extracted: "
            f"{total_activity_records}"
        )

        print(
            f"Total Workout records found: "
            f"{total_workout_records}"
        )

        print(
            f"Total Workout details extracted: "
            f"{total_workout_details}"
        )

        print(
            f"Total Body Energy records extracted: "
            f"{total_body_energy_records}"
        )

        print(
            f"Total Heart Health records extracted: "
            f"{total_heart_health_records}"
        )

        export_to_excel(
            all_bp_records,
            all_sleep_records,
            all_hrv_records,
            all_activity_records,
            all_workout_summary_records,
            all_workout_detail_records,
            all_body_energy_records,
            all_heart_health_records,
            daily_counts
        )

        print(
            "\nExtraction and Excel export are complete."
        )

    except Exception as error:
        print("\nERROR:")
        print(error)

        if driver is not None:
            try:
                driver.save_screenshot(
                    "debug_batch_data.png"
                )

                with open(
                    "debug_batch_data.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "\nDebug files saved:"
                )
                print(
                    "  debug_batch_data.png"
                )
                print(
                    "  debug_batch_data.xml"
                )

            except Exception:
                pass

    finally:
        if driver is not None:
            try:
                driver.quit()

                print(
                    "\nAppium session closed."
                )

            except Exception as quit_error:
                # The Appium session may already have expired or
                # terminated. At this point extraction/export has
                # already completed, so this is only a cleanup issue.
                print(
                    "\nAppium session was already closed "
                    "or could not be closed cleanly."
                )

                print(
                    "Cleanup message:",
                    type(quit_error).__name__
                )


if __name__ == "__main__":
    main()


