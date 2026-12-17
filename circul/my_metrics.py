"""Independent Home -> My Metrics -> More extraction.

Workflow:
    Home
    -> locate the "My Metrics" section
    -> click its "More" control
    -> verify the dedicated "Metrics" page
    -> collect the current displayed day's metric values
    -> scroll through the page until all requested metrics are seen
    -> return Home

This module intentionally does not reuse HRV/Activity/Insight detail parsers.
It reads only the values shown on the dedicated Metrics page.
"""

import re
import time
import xml.etree.ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy

from .navigation import open_home


MY_METRICS_FIELDS = [
    "asleep_time",
    "heart_rate",
    "activity_burn",
    "skin_temperature",
    "steps",
    "sleep_recovery",
    "mental_stress",
    "physical_stress",
    "hrv_sdnn",
    "hrv_rmssd",
    "sleep_debt",
]

# Display labels observed on the Metrics page. Keep aliases conservative and
# case/spacing-insensitive so small typography changes do not break parsing.
METRIC_LABELS = {
    "asleep_time": ["Asleep Time"],
    "heart_rate": ["Heart rate", "Heart Rate"],
    "activity_burn": ["Activity burn", "Activity Burn"],
    "skin_temperature": ["Skin temperature", "Skin Temperature"],
    "steps": ["Steps"],
    "sleep_recovery": ["Sleep recovery", "Sleep Recovery"],
    "mental_stress": ["Mental stress", "Mental Stress"],
    "physical_stress": ["Physical stress", "Physical Stress"],
    "hrv_sdnn": ["HRV(SDNN)", "HRV (SDNN)"],
    "hrv_rmssd": ["HRV(RMSSD)", "HRV (RMSSD)"],
    "sleep_debt": ["Sleep Debt", "Sleep debt"],
}


_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def _normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()
MISSING_METRIC_VALUES = {
    "",
    "--",
    "-",
    "—",
    "n/a",
    "na",
    "none",
    "null",
}


def _clean_metric_value(value):
    if value is None:
        return None

    text = str(value).strip()

    if _normalize_text(text) in MISSING_METRIC_VALUES:
        return None

    return text


def _parse_bounds(value):
    if not value:
        return None

    match = _BOUNDS_RE.fullmatch(value.strip())
    if not match:
        return None

    x1, y1, x2, y2 = map(int, match.groups())
    if x2 <= x1 or y2 <= y1:
        return None

    return {
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "center_x": (x1 + x2) // 2,
        "center_y": (y1 + y2) // 2,
    }


def _visible_exact_text(driver, text):
    target = _normalize_text(text)

    elements = driver.find_elements(
        AppiumBy.XPATH,
        '//*[@text]',
    )

    for element in elements:
        try:
            if not element.is_displayed():
                continue

            actual_text = element.get_attribute("text")

            if _normalize_text(actual_text) == target:
                return element

        except Exception:
            continue

    return None


def _home_scroll(driver, direction, percent=0.68):
    """Controlled Home-only vertical gesture."""
    if not driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/home_content",
    ):
        open_home(driver)

    before = driver.page_source
    size = driver.get_window_size()

    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "left": int(size["width"] * 0.08),
                "top": int(size["height"] * 0.18),
                "width": int(size["width"] * 0.84),
                "height": int(size["height"] * 0.66),
                "direction": direction,
                "percent": percent,
            },
        )
    except Exception:
        return False

    time.sleep(0.55)
    return driver.page_source != before


def _reset_home_toward_top(driver):
    no_move = 0

    for _ in range(10):
        moved = _home_scroll(
            driver,
            direction="up",
            percent=0.75,
        )

        if moved:
            no_move = 0
            continue

        no_move += 1
        if no_move >= 2:
            break


def _find_my_metrics_and_more(driver):
    """Find the Home My Metrics title and the nearest visible More control."""
    title = _visible_exact_text(driver, "MY METRICS")
    if title is None:
        return None, None

    try:
        title_rect = title.rect
        title_y = title_rect["y"] + title_rect["height"] / 2
    except Exception:
        title_y = None

    more_candidates = []
    for more_text in ("More", "MORE"):
        candidates = driver.find_elements(
            AppiumBy.XPATH,
            f'//*[@text="{more_text}"]',
        )

        for candidate in candidates:
            try:
                if not candidate.is_displayed():
                    continue

                rect = candidate.rect
                center_y = rect["y"] + rect["height"] / 2

                distance = (
                    abs(center_y - title_y)
                    if title_y is not None
                    else 0
                )

                more_candidates.append(
                    (distance, candidate)
                )
            except Exception:
                continue

    if not more_candidates:
        return title, None

    more_candidates.sort(key=lambda pair: pair[0])
    return title, more_candidates[0][1]


def open_my_metrics_page(driver):
    """Navigate Home -> My Metrics -> More -> Metrics."""
    open_home(driver)
    _reset_home_toward_top(driver)

    title = None
    more = None

    for scroll_number in range(12):
        title, more = _find_my_metrics_and_more(driver)

        if title is not None and more is not None:
            break

        print(
            f'My Metrics / More not visible. '
            f'Scrolling Home down {scroll_number + 1}...'
        )

        if not _home_scroll(
            driver,
            direction="down",
            percent=0.55,
        ):
            break

    if title is None:
        raise RuntimeError('Could not find "My Metrics" on Home.')

    if more is None:
        raise RuntimeError('Could not find the "More" control for My Metrics.')

    try:
        rect = more.rect
        driver.execute_script(
            "mobile: clickGesture",
            {
                "x": rect["x"] + rect["width"] // 2,
                "y": rect["y"] + rect["height"] // 2,
            },
        )
    except Exception:
        more.click()

    deadline = time.time() + 10
    while time.time() < deadline:
        if _visible_exact_text(driver, "Metrics") is not None:
            print("Metrics page opened.")
            time.sleep(0.8)
            return

        time.sleep(0.3)

    raise RuntimeError('Metrics page did not open after clicking "More".')


def _text_nodes_from_xml(driver):
    """Return visible non-empty text nodes in Android hierarchy order."""
    try:
        root = ET.fromstring(driver.page_source)
    except Exception:
        return []

    nodes = []

    for index, node in enumerate(root.iter()):
        text = (node.attrib.get("text") or "").strip()
        if not text:
            continue

        if node.attrib.get("displayed", "true").lower() == "false":
            continue

        nodes.append(
            {
                "index": index,
                "text": text,
                "normalized": _normalize_text(text),
                "bounds": _parse_bounds(node.attrib.get("bounds")),
            }
        )

    return nodes


def _label_lookup():
    lookup = {}

    for field, aliases in METRIC_LABELS.items():
        for alias in aliases:
            lookup[_normalize_text(alias)] = field

    return lookup


def _collect_current_metrics_view(driver, record):
    """Pair each visible metric label with the next visible textual value."""
    nodes = _text_nodes_from_xml(driver)
    label_lookup = _label_lookup()
    all_labels = set(label_lookup)

    ignored_values = {
        "metrics",
        "my metrics",
        "more",
    }

    for position, node in enumerate(nodes):
        field = label_lookup.get(node["normalized"])
        if field is None:
            continue

        # Find the first subsequent text that is not another metric label.
        # In the inspected UI each card exposes title followed by its value.
        value = None
        label_bounds = node.get("bounds")

        for candidate in nodes[position + 1:]:
            normalized = candidate["normalized"]

            if normalized in all_labels:
                break

            if normalized in ignored_values:
                continue

            candidate_bounds = candidate.get("bounds")

            # If geometry is available, reject text far outside this card.
            if label_bounds and candidate_bounds:
                vertical_gap = (
                    candidate_bounds["center_y"]
                    - label_bounds["center_y"]
                )

                if vertical_gap < -20:
                    continue

                if vertical_gap > 180:
                    break

            value = candidate["text"]
            break

        cleaned_value = _clean_metric_value(value)

        if cleaned_value is not None:
            record[field] = cleaned_value


def _largest_metrics_scrollable(driver):
    candidates = []

    for class_name in (
        "android.widget.ScrollView",
        "androidx.recyclerview.widget.RecyclerView",
        "android.widget.ListView",
    ):
        for element in driver.find_elements(
            AppiumBy.CLASS_NAME,
            class_name,
        ):
            try:
                if not element.is_displayed():
                    continue

                rect = element.rect
                area = rect["width"] * rect["height"]

                if area > 0:
                    candidates.append((area, element))
            except Exception:
                continue

    if not candidates:
        return None

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _scroll_metrics_once(driver):
    before = driver.page_source
    container = _largest_metrics_scrollable(driver)

    try:
        if container is not None:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId": container.id,
                    "direction": "down",
                    "percent": 0.65,
                },
            )
        else:
            size = driver.get_window_size()
            driver.execute_script(
                "mobile: swipeGesture",
                {
                    "left": int(size["width"] * 0.05),
                    "top": int(size["height"] * 0.14),
                    "width": int(size["width"] * 0.90),
                    "height": int(size["height"] * 0.78),
                    "direction": "up",
                    "percent": 0.65,
                },
            )
    except Exception:
        return False

    time.sleep(0.55)
    return driver.page_source != before


def extract_current_my_metrics(driver):
    """Collect all requested values from the currently displayed Metrics day."""
    record = {
        field: None
        for field in MY_METRICS_FIELDS
    }
    record["status"] = "Pending"

    for scroll_number in range(14):
        _collect_current_metrics_view(
            driver,
            record,
        )

        found_count = sum(
            1
            for field in MY_METRICS_FIELDS
            if record.get(field) not in {None, ""}
        )

        print(
            f"My Metrics viewport {scroll_number + 1}: "
            f"{found_count}/{len(MY_METRICS_FIELDS)} values collected"
        )

        if found_count == len(MY_METRICS_FIELDS):
            break

        if not _scroll_metrics_once(driver):
            break

    # One final read of the resting viewport.
    _collect_current_metrics_view(
        driver,
        record,
    )

    found_count = sum(
        1
        for field in MY_METRICS_FIELDS
        if record.get(field) not in {None, ""}
    )

    if found_count == len(MY_METRICS_FIELDS):
        record["status"] = "Extracted"
    elif found_count > 0:
        record["status"] = "Partial"
    else:
        record["status"] = "No Data"

    print("\nMy Metrics extracted:")
    for field in MY_METRICS_FIELDS:
        print(f"  {field}: {record.get(field)}")
    print("  status:", record["status"])

    return record


def _return_home(driver):
    """Return safely from Metrics to Home."""
    try:
        back_buttons = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/bar_back",
        )

        if back_buttons:
            back_buttons[0].click()
        else:
            driver.back()
    except Exception:
        try:
            driver.back()
        except Exception:
            pass

    time.sleep(0.8)

    try:
        open_home(driver)
    except Exception:
        pass


def extract_all_my_metrics_records(driver, wait=None):
    """Independent My Metrics phase.

    The dedicated Metrics screenshot supplied for this workflow does not expose
    a visible date selector, so this phase intentionally extracts the currently
    displayed day once. It does not duplicate one snapshot across START_DATE /
    END_DATE and pretend those are historical daily records.
    """
    print("\n")
    print("#" * 70)
    print("STARTING MY METRICS EXTRACTION PHASE")
    print("#" * 70)

    try:
        open_my_metrics_page(driver)
        record = extract_current_my_metrics(driver)
        return [record]

    except Exception as error:
        print(
            "MY METRICS PHASE ERROR:",
            type(error).__name__,
            error,
        )

        try:
            driver.save_screenshot(
                "debug_my_metrics_phase.png"
            )

            with open(
                "debug_my_metrics_phase.xml",
                "w",
                encoding="utf-8",
            ) as file:
                file.write(driver.page_source)
        except Exception:
            pass

        record = {
            field: None
            for field in MY_METRICS_FIELDS
        }
        record["status"] = (
            "My Metrics phase failed: "
            f"{type(error).__name__}"
        )
        return [record]

    finally:
        _return_home(driver)
