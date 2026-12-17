"""HRV navigation and extraction.

This module was split conservatively from the validated v11 monolith.
Business logic below ``empty_hrv_record`` is preserved.  Only the entry
navigation is hardened here.
"""

import re
import time
import xml.etree.ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .my_metrics import open_my_metrics_page
from .navigation import open_home, reset_home_toward_top, safe_home_scroll
from .ui_helpers import get_optional_text_by_id, parse_number_if_possible


def _parse_bounds(value):
    if not value:
        return None
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", str(value).strip())
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    return {
        "x1": x1, "y1": y1, "x2": x2, "y2": y2,
        "width": x2 - x1, "height": y2 - y1,
        "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2,
    }


def _tap_xy(driver, x, y):
    try:
        driver.execute_script("mobile: clickGesture", {"x": int(x), "y": int(y)})
        return True
    except Exception as error:
        print("Coordinate tap failed:", type(error).__name__, error)
        return False


def _wait_for_hrv_detail(driver, timeout=7):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            for title in driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/bar_start_text"):
                if str(title.text or "").strip() == "Detail HRV Information":
                    return True
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/daily_flow_child_rv"):
                return False
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/insight_rv"):
                return False
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/operation_nested"):
                return False
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _visible_on_screen(node, height):
    bounds = _parse_bounds(node.attrib.get("bounds"))
    if not bounds or bounds["width"] <= 0 or bounds["height"] <= 0:
        return False
    return 0 <= bounds["cy"] <= height


def _xml_action_for_anchor(driver, root_resource_id, anchor_texts=(), anchor_resource_ids=()):
    """Resolve an action from the current hierarchy without WebElement ancestors.

    We parse page_source locally, walk the real XML parent chain, prefer a
    card-local ``More`` row, and otherwise use the nearest reasonably-sized
    clickable ancestor.  The return value is a coordinate target, not a
    WebElement, so UiAutomator2 ancestor-axis quirks cannot suppress the click.
    """
    try:
        root = ET.fromstring(driver.page_source)
    except Exception:
        return None

    parent = {child: node for node in root.iter() for child in node}
    screen_h = driver.get_window_size()["height"]

    roots = [
        node for node in root.iter()
        if node.attrib.get("resource-id") == root_resource_id
    ]
    if not roots:
        return None
    scope = roots[0]
    scope_nodes = set(scope.iter())

    anchors = []
    for node in scope.iter():
        if not _visible_on_screen(node, screen_h):
            continue
        text = str(node.attrib.get("text") or "").strip()
        rid = node.attrib.get("resource-id")
        if text in anchor_texts or rid in anchor_resource_ids:
            anchors.append(node)

    for anchor in anchors:
        anchor_bounds = _parse_bounds(anchor.attrib.get("bounds"))
        current = anchor
        levels = 0

        while current is not None and current in scope_nodes and levels < 10:
            # Prefer the local More belonging to the smallest ancestor that
            # contains both the HRV anchor and a visible More below it.
            mores = []
            for node in current.iter():
                if str(node.attrib.get("text") or "").strip() != "More":
                    continue
                if not _visible_on_screen(node, screen_h):
                    continue
                b = _parse_bounds(node.attrib.get("bounds"))
                if not b:
                    continue
                if anchor_bounds and b["cy"] <= anchor_bounds["cy"]:
                    continue
                mores.append((b["cy"], node, b))

            if mores:
                mores.sort(key=lambda item: item[0])
                _, node, b = mores[0]
                return {
                    "x": b["cx"], "y": b["cy"],
                    "kind": "local More",
                    "anchor": str(anchor.attrib.get("text") or anchor.attrib.get("resource-id") or "HRV"),
                    "bounds": node.attrib.get("bounds"),
                }

            # If this ancestor itself owns a click listener, it is a controlled
            # fallback.  Avoid page-sized containers/navigation roots.
            if str(current.attrib.get("clickable")).lower() == "true":
                b = _parse_bounds(current.attrib.get("bounds"))
                if b and b["width"] <= 1060 and 50 <= b["height"] <= 1200:
                    return {
                        "x": b["cx"], "y": b["cy"],
                        "kind": "clickable card",
                        "anchor": str(anchor.attrib.get("text") or anchor.attrib.get("resource-id") or "HRV"),
                        "bounds": current.attrib.get("bounds"),
                    }

            if current is scope:
                break
            current = parent.get(current)
            levels += 1

    return None


def _try_hrv_action(driver, action, source):
    if not action:
        return False
    print(
        f"HRV action detected on {source}: {action['kind']} "
        f"anchor={action['anchor']} bounds={action['bounds']} "
        f"tap=({action['x']},{action['y']})"
    )
    if not _tap_xy(driver, action["x"], action["y"]):
        return False
    if _wait_for_hrv_detail(driver):
        print(f"Detail HRV Information opened from {source}.")
        time.sleep(2)
        return True
    print(f"Detected HRV action on {source}, but it did not open HRV detail.")
    return False


def _metrics_scroll_down(driver, percent=0.55):
    candidates = []
    for class_name in (
        "android.widget.ScrollView",
        "androidx.recyclerview.widget.RecyclerView",
        "android.widget.ListView",
    ):
        for element in driver.find_elements(AppiumBy.CLASS_NAME, class_name):
            try:
                if element.is_displayed():
                    r = element.rect
                    candidates.append((r["width"] * r["height"], element))
            except Exception:
                pass
    if not candidates:
        return False
    candidates.sort(key=lambda item: item[0], reverse=True)
    scrollable = candidates[0][1]
    before = driver.page_source
    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {"elementId": scrollable.id, "direction": "down", "percent": percent},
        )
    except Exception:
        return False
    time.sleep(0.45)
    return driver.page_source != before


def _open_hrv_from_metrics(driver):
    open_my_metrics_page(driver)

    for viewport in range(12):
        action = _xml_action_for_anchor(
            driver,
            # Metrics does not expose a stable root id in all builds; use the
            # Android content root so only currently-rendered hierarchy matters.
            "android:id/content",
            anchor_texts=("HRV(SDNN)", "HRV (SDNN)", "HRV(RMSSD)", "HRV (RMSSD)"),
        )
        if _try_hrv_action(driver, action, f"Metrics viewport {viewport + 1}"):
            return True

        if not _metrics_scroll_down(driver):
            break

    return False


def open_hrv_detail(driver):
    """Open HRV detail using XML-resolved coordinates rather than ancestors."""
    print("\nOpening HRV module...")
    open_home(driver)

    # Check current Home viewport before moving it.
    action = _xml_action_for_anchor(
        driver,
        "com.circul.zg29:id/home_content",
        anchor_texts=("HRV", "HRV(SDNN)", "HRV (SDNN)", "HRV(RMSSD)", "HRV (RMSSD)"),
        anchor_resource_ids=("com.circul.zg29:id/over_hrv_sdnn_diff",),
    )
    if _try_hrv_action(driver, action, "current Home viewport"):
        return
    if action:
        open_home(driver)

    reset_home_toward_top(driver)
    time.sleep(0.4)

    attempted = set()
    for viewport in range(12):
        action = _xml_action_for_anchor(
            driver,
            "com.circul.zg29:id/home_content",
            anchor_texts=("HRV", "HRV(SDNN)", "HRV (SDNN)", "HRV(RMSSD)", "HRV (RMSSD)"),
            anchor_resource_ids=("com.circul.zg29:id/over_hrv_sdnn_diff",),
        )

        if action:
            sig = (action["kind"], action["bounds"], action["anchor"])
            if sig not in attempted:
                attempted.add(sig)
                if _try_hrv_action(driver, action, f"Home viewport {viewport + 1}"):
                    return
                open_home(driver)

        print(f"HRV detail not opened yet. Scrolling Home down {viewport + 1}...")
        if not safe_home_scroll(driver, direction="down", percent=0.55):
            break

    print("No working HRV action found on Home. Trying Metrics...")
    if _open_hrv_from_metrics(driver):
        return

    raise RuntimeError("Could not open Detail HRV Information from Home or Metrics.")


def return_to_home_from_hrv(driver):
    back_buttons = driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/bar_back")
    if back_buttons:
        try:
            back_buttons[0].click()
        except Exception:
            driver.back()
    else:
        driver.back()
    time.sleep(0.7)
    open_home(driver)
    print("Returned to Home from HRV.")
    time.sleep(1)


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
