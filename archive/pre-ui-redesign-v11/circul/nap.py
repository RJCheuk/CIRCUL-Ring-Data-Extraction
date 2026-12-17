"""Nap Detail extraction from the expanded Sleep card on Insight.

Verified CIRCUL workflow:

    Insight
    -> select date
    -> locate Sleep card
    -> if Sleep is already expanded, keep it as-is
       otherwise click Sleep's local More once
    -> scan expanded Sleep rows until Nap | HH:MM-HH:MM is visible
    -> click the Nap row (right-side arrow first)
    -> confirm that Insight has been left
    -> collect Nap Sleep Stages / HR / RR / Skin Temperature
    -> return to Insight
    -> repeat for additional Naps

This module deliberately does NOT use the old normal-Sleep-detail Nap selector
workflow.  The verified path is through the expanded Sleep card on Insight.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy

from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .insight import (
    open_insight,
    scroll_insight_once,
    scroll_insight_to_top,
)
from .navigation import open_home
from .schemas import NAP_DETAIL_FIELDS
from .sleep import (
    collect_current_sleep_detail_view,
    make_empty_sleep_detail_fields,
    scroll_sleep_detail_once,
)
from . import insight_all


PACKAGE_PREFIX = "com.circul.zg29:id/"

INSIGHT_ROOT_ID = PACKAGE_PREFIX + "insight_rv"
SLIDE_TITLE_ID = PACKAGE_PREFIX + "insight_slide_title"
SLIDE_VALUE_ID = PACKAGE_PREFIX + "insight_slide_value"

NAP_TIME_ID = PACKAGE_PREFIX + "nap_time"
NAP_TYPE_ID = PACKAGE_PREFIX + "nap_text_type"

BACK_ID = PACKAGE_PREFIX + "bar_back"

TIME_RANGE_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2})\s*[-–—]\s*(\d{1,2}:\d{2})\s*$"
)

SLEEP_DETAIL_LABELS = {
    "bedtime",
    "wake up",
    "awake time",
    "rem time",
    "light time",
    "deep time",
    "asleep time",
    "sleep efficiency",
    "body movement",
    "hrv",
    "max hr",
    "avg hr",
    "avg spo2",
    "sleep recovery",
    "nap",
}


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def _key(text):
    return re.sub(
        r"[^a-z0-9]+",
        " ",
        str(text or "").lower(),
    ).strip()


def _parse_bounds(bounds_text):
    if not bounds_text:
        return None

    match = re.fullmatch(
        r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",
        str(bounds_text).strip(),
    )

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
        "width": x2 - x1,
        "height": y2 - y1,
        "center_x": (x1 + x2) // 2,
        "center_y": (y1 + y2) // 2,
    }


def _parse_root(driver):
    try:
        return ET.fromstring(driver.page_source)
    except Exception:
        return None


def _parent_map(root):
    if root is None:
        return {}

    return {
        child: parent
        for parent in root.iter()
        for child in parent
    }


def _text(node):
    if node is None:
        return ""

    for attribute in ("text", "content-desc"):
        value = str(
            node.attrib.get(attribute, "")
            or ""
        ).strip()

        if value:
            return value

    return ""


def _rid(node):
    if node is None:
        return ""

    return str(
        node.attrib.get(
            "resource-id",
            "",
        )
        or ""
    )


def _page_source(driver):
    try:
        return driver.page_source
    except Exception:
        return ""


def _is_insight(driver):
    try:
        return bool(
            driver.find_elements(
                AppiumBy.ID,
                INSIGHT_ROOT_ID,
            )
        )
    except Exception:
        return (
            INSIGHT_ROOT_ID
            in _page_source(driver)
        )


def _click_xy(driver, x, y):
    driver.execute_script(
        "mobile: clickGesture",
        {
            "x": int(x),
            "y": int(y),
        },
    )


def _click_bounds(driver, bounds):
    if not bounds:
        raise RuntimeError(
            "No clickable bounds were available."
        )

    _click_xy(
        driver,
        bounds["center_x"],
        bounds["center_y"],
    )


def _time_range_minutes(time_range):
    match = TIME_RANGE_RE.fullmatch(
        time_range or ""
    )

    if not match:
        return None

    def to_minutes(value):
        hour, minute = map(
            int,
            value.split(":"),
        )
        return hour * 60 + minute

    start = to_minutes(
        match.group(1)
    )
    end = to_minutes(
        match.group(2)
    )

    if end < start:
        end += 24 * 60

    return end - start


def _duration_minutes(value):
    if value is None:
        return None

    text = str(value).strip().lower()

    if not text:
        return None

    hours_match = re.search(
        r"(\d+(?:\.\d+)?)\s*h",
        text,
    )
    minutes_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:min|m)\b",
        text,
    )

    total = 0.0
    found = False

    if hours_match:
        total += (
            float(hours_match.group(1))
            * 60.0
        )
        found = True

    if minutes_match:
        total += float(
            minutes_match.group(1)
        )
        found = True

    if found:
        return total

    if re.fullmatch(
        r"\d+(?:\.\d+)?",
        text,
    ):
        return float(text)

    return None


# ---------------------------------------------------------------------------
# Detect Sleep expansion state and Nap rows
# ---------------------------------------------------------------------------


def _visible_sleep_detail_labels(driver):
    root = _parse_root(driver)
    found = set()

    if root is None:
        return found

    for node in root.iter():
        if _rid(node) != SLIDE_TITLE_ID:
            continue

        label = _key(
            _text(node)
        )

        if label in SLEEP_DETAIL_LABELS:
            found.add(label)

    for node in root.iter():
        if (
            _rid(node) == NAP_TIME_ID
            and TIME_RANGE_RE.fullmatch(
                _text(node)
            )
        ):
            found.add("nap")

    return found


def _logical_dedicated_nap_row(
    time_node,
    parents,
):
    current = parents.get(
        time_node
    )
    best = current

    for _ in range(6):
        if current is None:
            break

        has_time = False
        has_type = False

        for child in current.iter():
            if (
                _rid(child) == NAP_TIME_ID
                and TIME_RANGE_RE.fullmatch(
                    _text(child)
                )
            ):
                has_time = True

            if (
                _rid(child) == NAP_TYPE_ID
                and _key(
                    _text(child)
                ) == "nap"
            ):
                has_type = True

        if has_time:
            best = current

        if has_time and has_type:
            return current

        if _rid(current) == INSIGHT_ROOT_ID:
            break

        current = parents.get(
            current
        )

    return best


def _visible_nap_rows(driver):
    """Return visible Nap rows from the expanded Insight Sleep card."""

    root = _parse_root(driver)

    if root is None:
        return []

    parents = _parent_map(root)
    results = []
    seen = set()

    def add(
        time_range,
        row_node,
        value_node,
        source,
    ):
        if not TIME_RANGE_RE.fullmatch(
            time_range or ""
        ):
            return

        if time_range in seen:
            return

        row_bounds = (
            _parse_bounds(
                row_node.attrib.get(
                    "bounds"
                )
            )
            if row_node is not None
            else None
        )

        value_bounds = (
            _parse_bounds(
                value_node.attrib.get(
                    "bounds"
                )
            )
            if value_node is not None
            else None
        )

        if (
            not row_bounds
            and not value_bounds
        ):
            return

        seen.add(time_range)

        results.append(
            {
                "time_range": time_range,
                "row_bounds": row_bounds,
                "value_bounds": value_bounds,
                "source": source,
            }
        )

    # Primary observed structure:
    # insight_slide_title = Nap
    # insight_slide_value = HH:MM-HH:MM
    for title_node in root.iter():
        if (
            _rid(title_node)
            != SLIDE_TITLE_ID
        ):
            continue

        if (
            _key(
                _text(title_node)
            )
            != "nap"
        ):
            continue

        row = parents.get(
            title_node
        )

        if row is None:
            continue

        value_node = None

        for child in row.iter():
            if (
                _rid(child)
                == SLIDE_VALUE_ID
            ):
                value_node = child
                break

        if value_node is None:
            continue

        add(
            _text(value_node),
            row,
            value_node,
            "insight_slide",
        )

    # Fallback structure:
    # nap_text_type = Nap
    # nap_time = HH:MM-HH:MM
    for time_node in root.iter():
        if (
            _rid(time_node)
            != NAP_TIME_ID
        ):
            continue

        time_range = _text(
            time_node
        )

        if not TIME_RANGE_RE.fullmatch(
            time_range or ""
        ):
            continue

        row = _logical_dedicated_nap_row(
            time_node,
            parents,
        )

        add(
            time_range,
            row,
            time_node,
            "nap_time_resource",
        )

    return results


def _locate_sleep_card(driver):
    info = insight_all._locate_card(
        driver,
        ("Sleep",),
    )

    if not info:
        raise RuntimeError(
            "Could not locate the real Sleep "
            "card on Insight."
        )

    return info


def _local_sleep_more_bounds(driver):
    info = insight_all._find_visible_card(
        driver,
        ("Sleep",),
    )

    if not info:
        return None

    return insight_all._local_control_bounds(
        info,
        "More",
    )


def _ensure_sleep_expanded_and_collect_naps(
    driver,
    max_steps=40,
):
    """State-agnostic scan.

    Rules:
    - If Nap is already visible, use it immediately.
    - If Sleep detail rows are visible, Sleep is already expanded.
    - Click More only when Sleep is still clearly collapsed.
    - Never require Collapse to prove expansion.
    """

    _locate_sleep_card(driver)

    more_clicked = False
    expanded_seen = False
    no_move_count = 0
    found = {}

    for step in range(
        max_steps
    ):
        for entry in _visible_nap_rows(
            driver
        ):
            found[
                entry["time_range"]
            ] = entry

        labels = (
            _visible_sleep_detail_labels(
                driver
            )
        )

        if labels:
            if not expanded_seen:
                print(
                    "Sleep is already expanded; "
                    "visible detail rows:",
                    sorted(labels),
                )

            expanded_seen = True

        # Keep scanning a little after the first Nap so multiple Naps can
        # be collected when the app exposes more than one row.
        if found and no_move_count >= 1:
            break

        if (
            not expanded_seen
            and not more_clicked
        ):
            more = (
                _local_sleep_more_bounds(
                    driver
                )
            )

            if more:
                print(
                    "Sleep appears collapsed; "
                    "clicking its local More once."
                )

                _click_bounds(
                    driver,
                    more,
                )

                more_clicked = True
                time.sleep(0.9)

                # Do not require Collapse.  Real rows are the proof.
                immediate_naps = (
                    _visible_nap_rows(
                        driver
                    )
                )

                for entry in immediate_naps:
                    found[
                        entry["time_range"]
                    ] = entry

                if (
                    _visible_sleep_detail_labels(
                        driver
                    )
                ):
                    expanded_seen = True

        moved = scroll_insight_once(
            driver,
            direction="down",
            percent=0.16,
        )

        print(
            f"Nap scan step "
            f"{step + 1}: "
            f"expanded={expanded_seen}, "
            f"more_clicked={more_clicked}, "
            f"moved={moved}"
        )

        if moved:
            no_move_count = 0
        else:
            no_move_count += 1

        if no_move_count >= 2:
            break

        time.sleep(0.20)

    return list(
        found.values()
    )


def discover_naps_current_date(
    driver,
    target_date,
):
    """Discover every Nap in the selected Insight date."""

    if not _is_insight(driver):
        open_insight(driver)

    scroll_insight_to_top(
        driver
    )
    time.sleep(0.35)

    entries = (
        _ensure_sleep_expanded_and_collect_naps(
            driver
        )
    )

    summaries = []

    for index, entry in enumerate(
        entries,
        start=1,
    ):
        summaries.append(
            {
                "date": target_date.isoformat(),
                "nap_index": index,
                "nap_time_range": (
                    entry["time_range"]
                ),
                "type": "Nap",
            }
        )

    print(
        f"Naps found for "
        f"{target_date.isoformat()}: "
        f"{len(summaries)}"
    )

    for summary in summaries:
        print(
            f"  Nap "
            f"{summary['nap_index']}: "
            f"{summary['nap_time_range']}"
        )

    return summaries


def _relocate_exact_nap(
    driver,
    time_range,
    max_steps=40,
):
    """Re-find one exact Nap with fresh row bounds."""

    if not _is_insight(driver):
        open_insight(driver)

    scroll_insight_to_top(
        driver
    )
    time.sleep(0.35)

    _locate_sleep_card(driver)

    more_clicked = False
    expanded_seen = False
    no_move_count = 0

    for step in range(
        max_steps
    ):
        for entry in _visible_nap_rows(
            driver
        ):
            if (
                entry["time_range"]
                == time_range
            ):
                print(
                    f"Exact Nap re-located: "
                    f"{time_range} "
                    f"(source="
                    f"{entry['source']})"
                )
                return entry

        labels = (
            _visible_sleep_detail_labels(
                driver
            )
        )

        if labels:
            expanded_seen = True

        if (
            not expanded_seen
            and not more_clicked
        ):
            more = (
                _local_sleep_more_bounds(
                    driver
                )
            )

            if more:
                print(
                    "Re-locate path sees "
                    "collapsed Sleep; "
                    "clicking More once."
                )

                _click_bounds(
                    driver,
                    more,
                )

                more_clicked = True
                time.sleep(0.8)

        moved = scroll_insight_once(
            driver,
            direction="down",
            percent=0.16,
        )

        if moved:
            no_move_count = 0
        else:
            no_move_count += 1

        if no_move_count >= 2:
            break

        time.sleep(0.18)

    return None


# ---------------------------------------------------------------------------
# Open dedicated Nap detail
# ---------------------------------------------------------------------------


def _wait_for_nap_detail(
    driver,
    timeout=10,
):
    """Confirm navigation by stable departure from Insight.

    The verified Nap page does not need to expose the normal Sleep-detail
    title.  Actual detail content is validated afterwards by extraction.
    """

    deadline = (
        time.time()
        + timeout
    )
    away_polls = 0

    while (
        time.time()
        < deadline
    ):
        time.sleep(0.30)

        if _is_insight(driver):
            away_polls = 0
            continue

        away_polls += 1

        if away_polls >= 2:
            title_text = None

            try:
                title_nodes = (
                    driver.find_elements(
                        AppiumBy.ID,
                        PACKAGE_PREFIX
                        + "bar_start_text",
                    )
                )

                for node in title_nodes:
                    try:
                        candidate = (
                            node.text
                            or ""
                        ).strip()

                        if candidate:
                            title_text = (
                                candidate
                            )
                            break
                    except Exception:
                        pass

            except Exception:
                pass

            print(
                "Nap navigation confirmed: "
                "Insight feed is gone"
                + (
                    f"; child title="
                    f"{title_text!r}."
                    if title_text
                    else "."
                )
            )

            time.sleep(0.8)
            return True

    return False


def _click_nap_row(
    driver,
    entry,
):
    """Click one Nap using the verified right-arrow-first strategy."""

    time_range = (
        entry["time_range"]
    )

    bounds = (
        entry.get(
            "row_bounds"
        )
        or entry.get(
            "value_bounds"
        )
    )

    if not bounds:
        raise RuntimeError(
            f"Nap {time_range} "
            "has no usable row bounds."
        )

    attempts = [
        (
            "right-side arrow",
            (
                bounds["x1"]
                + int(
                    bounds["width"]
                    * 0.92
                )
            ),
            bounds["center_y"],
        ),
        (
            "row center",
            bounds["center_x"],
            bounds["center_y"],
        ),
    ]

    value_bounds = (
        entry.get(
            "value_bounds"
        )
    )

    if value_bounds:
        attempts.append(
            (
                "time value",
                value_bounds[
                    "center_x"
                ],
                value_bounds[
                    "center_y"
                ],
            )
        )

    for (
        attempt_number,
        (label, x, y),
    ) in enumerate(
        attempts,
        start=1,
    ):
        if not _is_insight(driver):
            break

        print(
            f"Clicking Nap "
            f"{time_range} "
            f"(attempt "
            f"{attempt_number}: "
            f"{label} at "
            f"{x},{y})"
        )

        _click_xy(
            driver,
            x,
            y,
        )

        if _wait_for_nap_detail(
            driver,
            timeout=7,
        ):
            print(
                f"Nap detail opened via "
                f"{label}: "
                f"{time_range}"
            )
            return True

        print(
            f"  {label} did not "
            "open a stable child page."
        )

    raise RuntimeError(
        f"Nap {time_range} "
        "was visible and clicked, "
        "but the detail page "
        "did not remain open."
    )


# ---------------------------------------------------------------------------
# Extract open Nap detail
# ---------------------------------------------------------------------------


def _empty_nap_record(
    target_date,
    summary,
    status,
):
    record = {
        field: None
        for field
        in NAP_DETAIL_FIELDS
    }

    record["date"] = (
        target_date.isoformat()
    )

    record["nap_time_range"] = (
        summary.get(
            "nap_time_range"
        )
    )

    record["status"] = status

    return record


def _extract_open_nap_detail(
    driver,
    target_date,
    summary,
):
    """Collect Sleep Stages / HR / RR / Skin Temperature."""

    detail = (
        make_empty_sleep_detail_fields()
    )

    # Capture the first viewport before moving.
    collect_current_sleep_detail_view(
        driver,
        detail,
    )

    for scroll_number in range(
        20
    ):
        collect_current_sleep_detail_view(
            driver,
            detail,
        )

        moved = (
            scroll_sleep_detail_once(
                driver,
                direction="down",
                percent=0.30,
            )
        )

        print(
            f"Nap "
            f"{summary['nap_index']} "
            f"detail scroll "
            f"{scroll_number + 1}; "
            f"moved={moved}"
        )

        if not moved:
            break

    collect_current_sleep_detail_view(
        driver,
        detail,
    )

    record = {
        "date": target_date.isoformat(),
        "nap_time_range": (
            summary.get(
                "nap_time_range"
            )
        ),
        "time_asleep": (
            detail.get(
                "time_asleep"
            )
        ),
        "sleep_period": (
            detail.get(
                "sleep_period"
            )
        ),
        "tracking_time": (
            detail.get(
                "tracking_time"
            )
        ),
        "awake_duration": (
            detail.get(
                "awake_duration"
            )
        ),
        "rem_duration": (
            detail.get(
                "rem_duration"
            )
        ),
        "light_duration": (
            detail.get(
                "light_duration"
            )
        ),
        "deep_duration": (
            detail.get(
                "deep_duration"
            )
        ),
        "hr_avg": (
            detail.get(
                "hr_avg"
            )
        ),
        "hr_max": (
            detail.get(
                "hr_max"
            )
        ),
        "hr_lowest": (
            detail.get(
                "hr_lowest"
            )
        ),
        "resp_avg": (
            detail.get(
                "resp_avg"
            )
        ),
        "resp_max": (
            detail.get(
                "resp_max"
            )
        ),
        "resp_lowest": (
            detail.get(
                "resp_lowest"
            )
        ),
        "skin_temp_avg": (
            detail.get(
                "skin_temp_avg"
            )
        ),
        "skin_temp_max": (
            detail.get(
                "skin_temp_max"
            )
        ),
        "skin_temp_lowest": (
            detail.get(
                "skin_temp_lowest"
            )
        ),
        "status": "Pending",
    }

    measurement_fields = [
        field
        for field
        in NAP_DETAIL_FIELDS
        if field
        not in {
            "date",
            "nap_time_range",
        }
    ]

    found_count = sum(
        1
        for field
        in measurement_fields
        if record.get(field)
        not in {
            None,
            "",
        }
    )

    # Safety guard: reject obvious main-Sleep contamination.
    nap_window = (
        _time_range_minutes(
            summary.get(
                "nap_time_range"
            )
        )
    )

    for duration_field in (
        "time_asleep",
        "sleep_period",
        "tracking_time",
    ):
        duration = (
            _duration_minutes(
                record.get(
                    duration_field
                )
            )
        )

        if (
            nap_window is not None
            and duration is not None
            and duration
            > nap_window + 30
        ):
            raise RuntimeError(
                "Nap detail plausibility "
                "check failed: "
                f"{duration_field}="
                f"{duration:g}min exceeds "
                f"Nap window="
                f"{nap_window}min "
                "by more than 30min; "
                "likely main Sleep data."
            )

    if (
        found_count
        == len(
            measurement_fields
        )
    ):
        record["status"] = (
            "Extracted"
        )

    elif found_count > 0:
        record["status"] = (
            "Partial"
        )

    else:
        record["status"] = (
            "No Data"
        )

    print(
        "\nNap Detail extracted "
        f"for Nap "
        f"{summary['nap_index']} "
        f"("
        f"{summary['nap_time_range']}"
        f"):"
    )

    for field in NAP_DETAIL_FIELDS:
        print(
            f"  {field}: "
            f"{record.get(field)}"
        )

    print(
        "  status:",
        record.get(
            "status"
        ),
    )

    return record


# ---------------------------------------------------------------------------
# Return to Insight
# ---------------------------------------------------------------------------


def _return_to_insight(
    driver,
):
    if _is_insight(driver):
        return True

    for _ in range(4):
        try:
            back_buttons = (
                driver.find_elements(
                    AppiumBy.ID,
                    BACK_ID,
                )
            )

            if back_buttons:
                back_buttons[
                    0
                ].click()
            else:
                driver.back()

        except Exception:
            try:
                driver.back()
            except Exception:
                pass

        deadline = (
            time.time()
            + 4.0
        )

        while (
            time.time()
            < deadline
        ):
            if _is_insight(driver):
                print(
                    "Returned to Insight "
                    "from Nap detail."
                )
                time.sleep(0.5)
                return True

            time.sleep(0.25)

    try:
        open_insight(driver)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Public extraction API
# ---------------------------------------------------------------------------


def extract_naps_current_date(
    driver,
    target_date,
):
    """Extract every Nap detail for the currently selected Insight date."""

    summaries = (
        discover_naps_current_date(
            driver,
            target_date,
        )
    )

    records = []

    for summary in summaries:
        print(
            "\n"
            + "-"
            * 60
        )

        print(
            f"OPENING NAP "
            f"{summary['nap_index']}: "
            f"{summary['nap_time_range']}"
        )

        try:
            entry = (
                _relocate_exact_nap(
                    driver,
                    summary[
                        "nap_time_range"
                    ],
                )
            )

            if entry is None:
                raise RuntimeError(
                    "Could not re-locate "
                    f"Nap row "
                    f"{summary['nap_time_range']}."
                )

            _click_nap_row(
                driver,
                entry,
            )

            record = (
                _extract_open_nap_detail(
                    driver,
                    target_date,
                    summary,
                )
            )

        except Exception as error:
            print(
                "NAP DETAIL ERROR:",
                type(error).__name__,
                error,
            )

            record = (
                _empty_nap_record(
                    target_date,
                    summary,
                    (
                        "Nap detail extraction "
                        "failed: "
                        f"{type(error).__name__}"
                    ),
                )
            )

            try:
                driver.save_screenshot(
                    "debug_nap_"
                    f"{target_date.isoformat()}_"
                    f"{summary['nap_index']}"
                    ".png"
                )

                with open(
                    "debug_nap_"
                    f"{target_date.isoformat()}_"
                    f"{summary['nap_index']}"
                    ".xml",
                    "w",
                    encoding="utf-8",
                ) as file:
                    file.write(
                        _page_source(
                            driver
                        )
                    )

            except Exception:
                pass

        records.append(
            record
        )

        if not _return_to_insight(
            driver
        ):
            raise RuntimeError(
                "Could not return to "
                "Insight after Nap detail."
            )

    return records


def extract_all_nap_detail_records(
    driver,
    wait,
):
    """Run verified Insight -> Sleep -> Nap Detail extraction for all dates."""

    records = []

    print("\n")
    print(
        "#"
        * 70
    )
    print(
        "STARTING NAP DETAIL "
        "EXTRACTION PHASE"
    )
    print(
        "#"
        * 70
    )

    open_insight(driver)

    try:
        for target_date in date_range(
            START_DATE,
            END_DATE,
        ):
            print(
                "\n"
                + "="
                * 60
            )

            print(
                "PROCESSING NAP DATE: "
                f"{target_date.isoformat()}"
            )

            print(
                "="
                * 60
            )

            scroll_insight_to_top(
                driver
            )
            time.sleep(0.5)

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

            try:
                day_records = (
                    extract_naps_current_date(
                        driver,
                        target_date,
                    )
                )

                records.extend(
                    day_records
                )

            except Exception as error:
                print(
                    "NAP PHASE DATE ERROR:",
                    type(error).__name__,
                    error,
                )

                try:
                    driver.save_screenshot(
                        "debug_nap_phase_"
                        f"{target_date.isoformat()}"
                        ".png"
                    )

                    with open(
                        "debug_nap_phase_"
                        f"{target_date.isoformat()}"
                        ".xml",
                        "w",
                        encoding="utf-8",
                    ) as file:
                        file.write(
                            _page_source(
                                driver
                            )
                        )

                except Exception:
                    pass

                try:
                    open_insight(
                        driver
                    )
                except Exception:
                    pass

    finally:
        try:
            open_home(driver)
        except Exception as error:
            print(
                "WARNING: Could not "
                "return to Home from "
                "Nap phase:",
                error,
            )

    return records
