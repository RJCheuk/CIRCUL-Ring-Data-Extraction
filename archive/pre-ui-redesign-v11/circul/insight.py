"""Insight extraction for Body Energy and Heart Health Predictions.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import re
import xml.etree.ElementTree as ET
import time
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .navigation import open_home
from .schemas import BODY_ENERGY_FIELDS, HEART_HEALTH_FIELDS
from .ui_helpers import get_optional_text_by_id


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

    A single unchanged hierarchy is not enough to prove that Insight is
    already at the top: immediately after date changes / card relayouts,
    Android can briefly return the same page source even though another
    upward gesture can still move the page.  Require two consecutive
    no-movement results before stopping.
    """

    no_move_count = 0

    for _ in range(24):
        moved = scroll_insight_once(
            driver,
            direction="up",
            percent=0.80
        )

        if moved:
            no_move_count = 0
            continue

        no_move_count += 1

        if no_move_count >= 2:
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

    Insight cards can render asynchronously after a date change.  If the
    requested card is not present during the first downward scan, it may be
    inserted above the current viewport a moment later.  Therefore search
    in multiple top-to-bottom passes instead of continuing downward forever.
    """

    max_passes = 3

    for pass_number in range(max_passes):
        scroll_insight_to_top(
            driver
        )

        # Give date-specific Insight cards a chance to finish rendering
        # before we scroll past where Body Energy normally appears.
        warmup_checks = (
            5
            if pass_number == 0
            else 3
        )

        for _ in range(warmup_checks):
            title_element = (
                _find_visible_exact_text(
                    driver,
                    title_text
                )
            )

            if title_element is not None:
                break

            time.sleep(0.45)

        for _ in range(24):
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
                percent=0.34
            )

            if not moved:
                break

        if pass_number < max_passes - 1:
            print(
                f'Insight card "{title_text}" was not found on pass '
                f'{pass_number + 1}; resetting to top and retrying...'
            )
            time.sleep(0.8)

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
        "collapse_bounds": None,
        "title_bounds": None,
        "card_bounds": None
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
    result["title_bounds"] = _parse_android_bounds(
        title_node.attrib.get(
            "bounds"
        )
    )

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

    if card is not None:
        result["card_bounds"] = _parse_android_bounds(
            card.attrib.get(
                "bounds"
            )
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


HHP_DETAIL_RESOURCE_IDS = {
    "score_number":
        "health_score",

    "heart_rate_average":
        "tv_current_pr_ave",

    "heart_rate_max":
        "tv_current_pr_max",

    "heart_rate_lowest":
        "tv_current_pr_min",

    "score_average":
        "tv_score_ave",

    "score_today":
        "tv_score_today",

    "score_diff":
        "tv_score_diff",

    "sdnn_average":
        "tv_sdnn_ave",

    "sdnn_today":
        "tv_sdnn_today",

    "sdnn_diff":
        "tv_sdnn_diff",

    "average_hr_average":
        "tv_pr_ave",

    "average_hr_today":
        "tv_pr_today",

    "average_hr_diff":
        "tv_pr_diff"
}


HHP_DETAIL_UNITS = {
    "heart_rate_average": "bpm",
    "heart_rate_max": "bpm",
    "heart_rate_lowest": "bpm",
    "sdnn_average": "ms",
    "sdnn_today": "ms",
    "sdnn_diff": "ms",
    "average_hr_average": "bpm",
    "average_hr_today": "bpm",
    "average_hr_diff": "bpm"
}


def _append_hhp_unit(
    value,
    unit
):
    """Reconstruct the unit-bearing value displayed by CIRCUL."""

    value = normalize_insight_raw_value(
        value
    )

    if value is None:
        return None

    text = str(value).strip()

    if not unit:
        return text

    if text.lower().endswith(
        unit.lower()
    ):
        return text

    return f"{text}{unit}"


def _collect_heart_health_detail_view(
    driver,
    record,
    observed_fields
):
    """Collect all HHP detail values exposed in the current viewport."""

    prefix = "com.circul.zg29:id/"

    for field, short_id in HHP_DETAIL_RESOURCE_IDS.items():
        value = get_optional_text_by_id(
            driver,
            prefix + short_id
        )

        if value is None:
            continue

        observed_fields.add(
            field
        )

        record[field] = _append_hhp_unit(
            value,
            HHP_DETAIL_UNITS.get(
                field
            )
        )


def _wait_for_heart_health_detail(
    driver,
    timeout=12
):
    """Wait until the dedicated Heart health predictions detail opens."""

    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            title = get_optional_text_by_id(
                driver,
                "com.circul.zg29:id/bar_start_text"
            )

            score_nodes = driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/health_score"
            )

            if (
                title == "Heart health predictions"
                and score_nodes
            ):
                return True

        except Exception:
            pass

        time.sleep(0.35)

    return False


def _open_heart_health_detail(
    driver
):
    """
    Open the dedicated HHP detail page from the expanded Insight card.

    Prefer XML-derived card bounds after expansion. This avoids a fragile
    second Appium ancestor lookup when RecyclerView virtualization briefly
    removes the visible title node after the card changes height.
    """

    title_text = "Heart health predictions"

    ensure_insight_card_expanded(
        driver,
        title_text
    )

    state = _inspect_insight_card_state(
        driver,
        title_text
    )

    card_bounds = state.get(
        "card_bounds"
    )

    if card_bounds is None:
        bring_insight_title_into_working_position(
            driver,
            title_text
        )

        state = _inspect_insight_card_state(
            driver,
            title_text
        )

        card_bounds = state.get(
            "card_bounds"
        )

    if card_bounds is not None:
        driver.execute_script(
            "mobile: clickGesture",
            {
                "x":
                    card_bounds["x1"]
                    + int(
                        (
                            card_bounds["x2"]
                            - card_bounds["x1"]
                        )
                        * 0.62
                    ),

                "y":
                    card_bounds["y1"]
                    + int(
                        (
                            card_bounds["y2"]
                            - card_bounds["y1"]
                        )
                        * 0.30
                    )
            }
        )

    else:
        cards = driver.find_elements(
            AppiumBy.XPATH,
            '//*[@text="Heart health predictions"]'
            '/ancestor::*[@clickable="true"][1]'
        )

        if not cards:
            raise RuntimeError(
                "Could not relocate the clickable Heart health "
                "predictions card after expansion."
            )

        card = cards[0]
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
                        * 0.30
                    )
            }
        )

    if not _wait_for_heart_health_detail(
        driver,
        timeout=12
    ):
        raise RuntimeError(
            "Heart health predictions card was clicked, "
            "but its detail page did not open."
        )

    print(
        "Heart health predictions detail opened."
    )

    time.sleep(1)

def _get_heart_health_detail_scroll_view(
    driver
):
    """Return the inspected HHP detail vertical ScrollView."""

    scroll_views = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/msg_layout"
    )

    if scroll_views:
        return scroll_views[0]

    candidates = driver.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.ScrollView"
    )

    best = None
    best_area = -1

    for element in candidates:
        try:
            rect = element.rect
            area = rect["width"] * rect["height"]

            if area > best_area:
                best = element
                best_area = area

        except Exception:
            continue

    return best


def _extract_heart_health_detail(
    driver,
    target_date
):
    """Read all 13 requested HHP detail fields across the detail page."""

    record = empty_heart_health_record(
        target_date,
        status="Pending"
    )

    observed_fields = set()

    expected_fields = (
        set(
            HEART_HEALTH_FIELDS
        )
        - {
            "date"
        }
    )

    for scroll_number in range(
        12
    ):
        _collect_heart_health_detail_view(
            driver,
            record,
            observed_fields
        )

        if (
            expected_fields
            <= observed_fields
        ):
            break

        scroll_view = (
            _get_heart_health_detail_scroll_view(
                driver
            )
        )

        if scroll_view is None:
            break

        before = driver.page_source

        try:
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

        except Exception:
            rect = scroll_view.rect

            driver.execute_script(
                "mobile: swipeGesture",
                {
                    "left": rect["x"],
                    "top": rect["y"],
                    "width": rect["width"],
                    "height": rect["height"],
                    "direction": "up",
                    "percent": 0.55
                }
            )

            can_scroll_more = True

        time.sleep(0.6)

        after = driver.page_source

        print(
            f"HHP detail scroll {scroll_number + 1}; "
            f"can_scroll_more={can_scroll_more}"
        )

        if after == before:
            break

    _collect_heart_health_detail_view(
        driver,
        record,
        observed_fields
    )

    if (
        expected_fields
        <= observed_fields
    ):
        record["status"] = "Extracted"

    elif observed_fields:
        record["status"] = "Partial"

    else:
        record["status"] = "No Data"

    return record


def _return_to_insight_from_heart_health_detail(
    driver
):
    """Return safely from HHP detail to the Insight feed."""

    try:
        back_buttons = driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/bar_back"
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

    deadline = time.time() + 6

    while time.time() < deadline:
        try:
            if driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/insight_rv"
            ):
                print(
                    "Returned to Insight from Heart health detail."
                )
                time.sleep(0.8)
                return True

        except Exception:
            pass

        time.sleep(0.35)

    try:
        open_insight(
            driver
        )
        return True

    except Exception:
        return False


def extract_heart_health_current_date(
    driver,
    target_date
):
    """
    Extract Heart health predictions from the dedicated detail page.

    Workflow:
        Insight
        -> expand / locate Heart health predictions
        -> click the card body
        -> dedicated detail page
        -> scroll through all requested fields
        -> return to Insight
    """

    record = empty_heart_health_record(
        target_date,
        status="Pending"
    )

    detail_opened = False

    try:
        _open_heart_health_detail(
            driver
        )

        detail_opened = True

        record = _extract_heart_health_detail(
            driver,
            target_date
        )

    finally:
        # Only press Back when the dedicated detail page was actually
        # reached. If opening the card itself failed, remain on Insight
        # so the outer date loop can recover normally.
        if detail_opened:
            recovered = (
                _return_to_insight_from_heart_health_detail(
                    driver
                )
            )

            if not recovered:
                print(
                    "WARNING: Could not confirm return to Insight "
                    "after Heart health detail."
                )

    print(
        "\nHeart Health Predictions detail extracted:"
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
