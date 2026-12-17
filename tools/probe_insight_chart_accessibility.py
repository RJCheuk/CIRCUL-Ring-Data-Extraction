#!/usr/bin/env python3
"""
CIRCUL Insight chart-value accessibility probe.

Purpose
-------
This is a standalone diagnostic script. It does NOT import or modify
circul.insight_all and does NOT write extraction data to Excel.

It checks whether the following chart/summary values are actually exposed
to Appium / UiAutomator2's Android accessibility hierarchy:

1. Activity chart:
   - Steps %
   - Time %
   - Calories %

2. HRV chart:
   - BASE xx.xxms

3. Heart health predictions chart:
   - Avg xx

The script:
- connects to the existing CIRCUL Android app through Appium
- opens Insight
- locates the three real Insight cards
- saves a screenshot and raw XML for each card viewport
- dumps every node in each card with:
    class / text / content-desc / resource-id / bounds
- distinguishes expanded slide-row values from summary/chart values
- prints a final diagnosis:
    DIRECTLY ACCESSIBLE
    RESOURCE CANDIDATE ONLY
    NOT EXPOSED IN ACCESSIBILITY TREE

Important
---------
This script deliberately does NOT use OCR.
If a value is visibly present on screen but this probe cannot find it in
text/content-desc/resource-id, that is strong evidence that the value is
drawn inside a Canvas/custom View and cannot be read directly by
UiAutomator2/Appium.

Run
---
1. Start Appium as usual.
2. Make sure the emulator/device is connected.
3. Make sure CIRCUL is logged in.
4. Ideally leave CIRCUL on the date you want to inspect.
5. From the project root:

    python probe_insight_chart_accessibility.py

Optional environment variables:
    CIRCUL_APPIUM_SERVER=http://127.0.0.1:4723
    CIRCUL_DEVICE_ID=emulator-5554
    CIRCUL_PROBE_OUTPUT=chart_probe_output

This script only probes the currently selected Insight date.
It prints that selected date at startup so you can verify it.
"""

from __future__ import annotations

import json
import os
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# =====================================================================
# Configuration
# =====================================================================

APPIUM_SERVER = os.environ.get(
    "CIRCUL_APPIUM_SERVER",
    "http://127.0.0.1:4723",
)

DEVICE_ID = os.environ.get(
    "CIRCUL_DEVICE_ID",
    "emulator-5554",
)

PACKAGE = "com.circul.zg29"
SPLASH_ACTIVITY = "com.zhaoguan.zg29.activity.SplashActivity"

OUTPUT_DIR = Path(
    os.environ.get(
        "CIRCUL_PROBE_OUTPUT",
        "chart_probe_output",
    )
)

INSIGHT_TAB_ID = f"{PACKAGE}:id/tab_insight_linear"
INSIGHT_ROOT_ID = f"{PACKAGE}:id/insight_rv"
SELECTED_DATE_ID = f"{PACKAGE}:id/tab_sleep_text"

CARD_TITLE_CONTAINER_ID = f"{PACKAGE}:id/debt_linear_title"
SLIDE_TITLE_ID = f"{PACKAGE}:id/insight_slide_title"
SLIDE_VALUE_ID = f"{PACKAGE}:id/insight_slide_value"

CARDS = {
    "activity": ("Activity",),
    "hrv": ("HRV",),
    "heart_health": (
        "Heart health predictions",
        "Heart Health Predictions",
    ),
}


# =====================================================================
# Basic utilities
# =====================================================================

def key(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(
        r"[^a-z0-9]+",
        " ",
        str(value).lower(),
    ).strip()


def raw_attr(node, name: str) -> str:
    return str(node.attrib.get(name, "") or "").strip()


def node_text(node) -> str:
    return raw_attr(node, "text")


def node_desc(node) -> str:
    # UiAutomator2 page source normally serializes accessibility description
    # as content-desc.
    return raw_attr(node, "content-desc")


def node_rid(node) -> str:
    return raw_attr(node, "resource-id")


def parse_bounds(text: str):
    m = re.fullmatch(
        r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",
        text or "",
    )
    if not m:
        return None

    x1, y1, x2, y2 = map(int, m.groups())

    if x2 <= x1 or y2 <= y1:
        return None

    return {
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "cx": (x1 + x2) // 2,
        "cy": (y1 + y2) // 2,
        "width": x2 - x1,
        "height": y2 - y1,
    }


def parent_map(root):
    return {
        child: parent
        for parent in root.iter()
        for child in parent
    }


def parse_page(driver):
    return ET.fromstring(driver.page_source)


def source_changed(driver, before: str) -> bool:
    try:
        return driver.page_source != before
    except Exception:
        return True


# =====================================================================
# Driver / Insight navigation
# =====================================================================

def create_driver():
    options = UiAutomator2Options()

    options.set_capability("platformName", "Android")
    options.set_capability("appium:automationName", "UiAutomator2")
    options.set_capability("appium:udid", DEVICE_ID)
    options.set_capability("appium:appPackage", PACKAGE)
    options.set_capability("appium:appActivity", SPLASH_ACTIVITY)
    options.set_capability(
        "appium:appWaitActivity",
        "com.zhaoguan.zg29.activity.*",
    )
    options.set_capability("appium:noReset", True)

    print(f"Connecting to Appium: {APPIUM_SERVER}")
    print(f"Device: {DEVICE_ID}")

    driver = webdriver.Remote(
        APPIUM_SERVER,
        options=options,
    )

    print("Connected.")
    return driver


def open_insight(driver):
    for attempt in range(6):
        tabs = driver.find_elements(
            AppiumBy.ID,
            INSIGHT_TAB_ID,
        )

        if tabs:
            tabs[0].click()

            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located(
                    (
                        AppiumBy.ID,
                        INSIGHT_ROOT_ID,
                    )
                )
            )

            time.sleep(1.2)
            return

        if attempt < 5:
            driver.back()
            time.sleep(0.8)

    raise RuntimeError("Could not navigate to Insight.")


def selected_date_text(driver):
    elements = driver.find_elements(
        AppiumBy.ID,
        SELECTED_DATE_ID,
    )

    for element in elements:
        try:
            text = (element.text or "").strip()
            if text:
                return text
        except Exception:
            pass

    return None


def get_insight_scroll_view(driver):
    candidates = driver.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.ScrollView",
    )

    best = None
    best_area = -1

    for element in candidates:
        try:
            rect = element.rect
            area = rect["width"] * rect["height"]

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
    percent=0.30,
):
    scroll_view = get_insight_scroll_view(driver)

    if scroll_view is None:
        return False

    before = driver.page_source

    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId": scroll_view.id,
                "direction": direction,
                "percent": percent,
            },
        )

    except Exception:
        rect = scroll_view.rect

        # For swipeGesture, swiping up reveals content below.
        swipe_direction = (
            "up"
            if direction == "down"
            else "down"
        )

        driver.execute_script(
            "mobile: swipeGesture",
            {
                "left": rect["x"],
                "top": rect["y"],
                "width": rect["width"],
                "height": rect["height"],
                "direction": swipe_direction,
                "percent": min(
                    max(percent, 0.20),
                    0.80,
                ),
            },
        )

    time.sleep(0.45)

    return source_changed(driver, before)


def scroll_insight_to_top(driver):
    no_move = 0

    for _ in range(24):
        moved = scroll_insight_once(
            driver,
            direction="up",
            percent=0.80,
        )

        if moved:
            no_move = 0
        else:
            no_move += 1

        if no_move >= 2:
            break


# =====================================================================
# Real card detection
# =====================================================================

def top_card_for_node(node, parents):
    current = node
    fallback = None

    while current is not None:
        if (
            current.tag == "android.widget.FrameLayout"
            and raw_attr(current, "clickable") == "true"
        ):
            fallback = current

            parent = parents.get(current)

            if (
                parent is not None
                and node_rid(parent) == INSIGHT_ROOT_ID
            ):
                return current

        current = parents.get(current)

    return fallback


def is_real_card_header(node, card, parents):
    # An expanded row can itself say "HRV". Never treat slide rows as card
    # headers.
    if node_rid(node) == SLIDE_TITLE_ID:
        return False

    current = parents.get(node)

    while (
        current is not None
        and current is not card
    ):
        if node_rid(current) == CARD_TITLE_CONTAINER_ID:
            return True

        current = parents.get(current)

    return False


def find_visible_card(driver, aliases):
    root = parse_page(driver)
    parents = parent_map(root)
    wanted = {key(alias) for alias in aliases}

    for node in root.iter():
        candidates = {
            key(node_text(node)),
            key(node_desc(node)),
        }

        if not (wanted & candidates):
            continue

        card = top_card_for_node(
            node,
            parents,
        )

        if (
            card is not None
            and is_real_card_header(
                node,
                card,
                parents,
            )
        ):
            return {
                "root": root,
                "card": card,
                "title_node": node,
                "title": node_text(node) or node_desc(node),
                "parents": parents,
            }

    return None


def locate_card(
    driver,
    aliases,
    max_scrolls=36,
):
    scroll_insight_to_top(driver)
    time.sleep(0.4)

    for _ in range(max_scrolls + 1):
        found = find_visible_card(
            driver,
            aliases,
        )

        if found:
            return found

        if not scroll_insight_once(
            driver,
            direction="down",
            percent=0.24,
        ):
            break

    return None


# =====================================================================
# Node classification
# =====================================================================

def has_ancestor_rid(
    node,
    parents,
    wanted_rid,
    stop=None,
):
    current = parents.get(node)

    while (
        current is not None
        and current is not stop
    ):
        if node_rid(current) == wanted_rid:
            return True

        current = parents.get(current)

    return False


def node_record(
    node,
    parents,
    card,
):
    text = node_text(node)
    desc = node_desc(node)
    rid = node_rid(node)
    bounds = raw_attr(node, "bounds")
    cls = raw_attr(node, "class") or node.tag

    return {
        "class": cls,
        "text": text,
        "content_desc": desc,
        "resource_id": rid,
        "bounds": bounds,
        "clickable": raw_attr(node, "clickable"),
        "displayed": raw_attr(node, "displayed"),
        "inside_slide_row": (
            node_rid(node) in {SLIDE_TITLE_ID, SLIDE_VALUE_ID}
            or has_ancestor_rid(
                node,
                parents,
                SLIDE_TITLE_ID,
                stop=card,
            )
        ),
    }


def card_node_records(card):
    parents = parent_map(card)

    return [
        node_record(
            node,
            parents,
            card,
        )
        for node in card.iter()
    ]


def all_exposed_strings(record):
    result = []

    for source_name in (
        "text",
        "content_desc",
        "resource_id",
    ):
        value = (
            record.get(source_name)
            or ""
        ).strip()

        if value:
            result.append(
                (
                    source_name,
                    value,
                )
            )

    return result


# =====================================================================
# Detection rules
# =====================================================================

PERCENT_RE = re.compile(
    r"(?<![\d.])"
    r"\d{1,3}(?:\.\d+)?"
    r"\s*%"
)

HRV_BASE_RE = re.compile(
    r"\bBASE\s*"
    r"[-+]?\d+(?:\.\d+)?"
    r"\s*ms\b",
    re.IGNORECASE,
)

HHP_AVERAGE_RE = re.compile(
    r"^\s*Avg\s+"
    r"[-+]?\d+(?:\.\d+)?"
    r"\s*$",
    re.IGNORECASE,
)


def detect_activity(records):
    exact_summary_percent_nodes = []
    percent_anywhere = []
    resource_candidates = []

    for rec in records:
        for source, value in all_exposed_strings(rec):
            matches = PERCENT_RE.findall(value)

            if matches:
                item = {
                    "source": source,
                    "value": value,
                    "matches": matches,
                    "resource_id": rec["resource_id"],
                    "bounds": rec["bounds"],
                    "inside_slide_row": rec["inside_slide_row"],
                }

                percent_anywhere.append(item)

                # We specifically care about chart percentages, not expanded
                # "Activity Time progress" rows.
                if not rec["inside_slide_row"]:
                    exact_summary_percent_nodes.append(
                        item
                    )

            rid_key = key(rec["resource_id"])

            if (
                rec["resource_id"]
                and any(
                    token in rid_key
                    for token in (
                        "step",
                        "time",
                        "cal",
                        "burn",
                        "goal",
                        "progress",
                    )
                )
            ):
                resource_candidates.append(
                    {
                        "resource_id": rec["resource_id"],
                        "text": rec["text"],
                        "content_desc": rec["content_desc"],
                        "bounds": rec["bounds"],
                    }
                )

    direct_values = []

    for item in exact_summary_percent_nodes:
        for match in item["matches"]:
            value = match.replace(" ", "")

            if value not in direct_values:
                direct_values.append(value)

    # For this card we expect three distinct summary/chart percentages.
    direct = len(direct_values) >= 3

    return {
        "status": (
            "DIRECTLY ACCESSIBLE"
            if direct
            else (
                "RESOURCE CANDIDATE ONLY"
                if resource_candidates
                else "NOT EXPOSED IN ACCESSIBILITY TREE"
            )
        ),
        "direct_summary_percent_values": direct_values,
        "summary_percent_nodes": exact_summary_percent_nodes,
        "all_percent_nodes": percent_anywhere,
        "resource_candidates": resource_candidates,
    }


def detect_hrv(records):
    direct_matches = []
    resource_candidates = []

    for rec in records:
        for source, value in all_exposed_strings(rec):
            if HRV_BASE_RE.search(value):
                direct_matches.append(
                    {
                        "source": source,
                        "value": value,
                        "resource_id": rec["resource_id"],
                        "bounds": rec["bounds"],
                    }
                )

        rid_key = key(rec["resource_id"])

        if (
            rec["resource_id"]
            and "base" in rid_key
        ):
            resource_candidates.append(
                {
                    "resource_id": rec["resource_id"],
                    "text": rec["text"],
                    "content_desc": rec["content_desc"],
                    "bounds": rec["bounds"],
                }
            )

    return {
        "status": (
            "DIRECTLY ACCESSIBLE"
            if direct_matches
            else (
                "RESOURCE CANDIDATE ONLY"
                if resource_candidates
                else "NOT EXPOSED IN ACCESSIBILITY TREE"
            )
        ),
        "direct_matches": direct_matches,
        "resource_candidates": resource_candidates,
    }


def detect_heart_health(records):
    direct_matches = []
    resource_candidates = []

    for rec in records:
        # Search the actual accessibility name/text.
        for source in (
            "text",
            "content_desc",
        ):
            value = (
                rec.get(source)
                or ""
            ).strip()

            if HHP_AVERAGE_RE.fullmatch(value):
                direct_matches.append(
                    {
                        "source": source,
                        "value": value,
                        "resource_id": rec["resource_id"],
                        "bounds": rec["bounds"],
                    }
                )

        rid_key = key(rec["resource_id"])

        # Keep this intentionally broad for diagnostics, but exclude obvious
        # HR measurement rows when deciding whether a likely chart resource
        # exists.
        if (
            rec["resource_id"]
            and any(
                token in rid_key
                for token in (
                    "average",
                    "avg",
                    "mean",
                )
            )
        ):
            resource_candidates.append(
                {
                    "resource_id": rec["resource_id"],
                    "text": rec["text"],
                    "content_desc": rec["content_desc"],
                    "bounds": rec["bounds"],
                }
            )

    return {
        "status": (
            "DIRECTLY ACCESSIBLE"
            if direct_matches
            else (
                "RESOURCE CANDIDATE ONLY"
                if resource_candidates
                else "NOT EXPOSED IN ACCESSIBILITY TREE"
            )
        ),
        "direct_matches": direct_matches,
        "resource_candidates": resource_candidates,
    }


# =====================================================================
# Output
# =====================================================================

def save_card_artifacts(
    driver,
    name,
    card_info,
    records,
):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    driver.save_screenshot(
        str(
            OUTPUT_DIR
            / f"{name}_viewport.png"
        )
    )

    full_source = driver.page_source

    (
        OUTPUT_DIR
        / f"{name}_viewport.xml"
    ).write_text(
        full_source,
        encoding="utf-8",
    )

    # Card-only XML subtree.
    card_xml = ET.tostring(
        card_info["card"],
        encoding="unicode",
    )

    (
        OUTPUT_DIR
        / f"{name}_card.xml"
    ).write_text(
        card_xml,
        encoding="utf-8",
    )

    (
        OUTPUT_DIR
        / f"{name}_nodes.json"
    ).write_text(
        json.dumps(
            records,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def print_node_table(records):
    interesting = []

    for rec in records:
        if (
            rec["text"]
            or rec["content_desc"]
            or rec["resource_id"]
        ):
            interesting.append(rec)

    for index, rec in enumerate(
        interesting,
        start=1,
    ):
        print(
            f"  [{index:02d}] "
            f"class={rec['class']}"
        )

        if rec["text"]:
            print(
                f"       text={rec['text']!r}"
            )

        if rec["content_desc"]:
            print(
                "       content-desc="
                f"{rec['content_desc']!r}"
            )

        if rec["resource_id"]:
            print(
                "       resource-id="
                f"{rec['resource_id']!r}"
            )

        if rec["bounds"]:
            print(
                f"       bounds={rec['bounds']}"
            )

        if rec["inside_slide_row"]:
            print(
                "       [expanded slide row]"
            )


def print_detection(
    name,
    result,
):
    print()
    print("-" * 68)
    print(f"DIAGNOSIS: {name}")
    print("-" * 68)
    print(f"Status: {result['status']}")

    if name == "Activity chart percentages":
        print(
            "Direct non-slide percentage values: "
            f"{result['direct_summary_percent_values']}"
        )

        if result["all_percent_nodes"]:
            print(
                f"All accessible percentage-bearing nodes: "
                f"{len(result['all_percent_nodes'])}"
            )

    elif name == "HRV Base":
        print(
            f"Direct BASE matches: "
            f"{len(result['direct_matches'])}"
        )

    elif name == "Heart Health Average":
        print(
            f"Direct 'Avg <number>' matches: "
            f"{len(result['direct_matches'])}"
        )

    resource_candidates = result.get(
        "resource_candidates",
        [],
    )

    if resource_candidates:
        print("Resource-id candidates:")

        for item in resource_candidates:
            print(
                "  - "
                f"rid={item['resource_id']!r} "
                f"text={item.get('text')!r} "
                f"desc={item.get('content_desc')!r} "
                f"bounds={item.get('bounds')}"
            )


def interpretation_lines(results):
    lines = []

    activity = results["activity"]
    hrv = results["hrv"]
    hhp = results["heart_health"]

    lines.append("FINAL INTERPRETATION")
    lines.append("=" * 68)

    if (
        activity["status"]
        == "DIRECTLY ACCESSIBLE"
    ):
        lines.append(
            "Activity chart percentages ARE directly exposed "
            "to Appium/UiAutomator2."
        )
    else:
        lines.append(
            "Activity chart percentages are NOT all directly exposed "
            "as accessibility text. If the percentages are visible in the "
            "saved screenshot, use the expanded progress rows as the safest "
            "semantic fallback."
        )

    if hrv["status"] == "DIRECTLY ACCESSIBLE":
        lines.append(
            "HRV Base IS directly exposed and should be read directly."
        )
    else:
        lines.append(
            "HRV Base is NOT directly exposed as an accessibility string. "
            "If BASE is visibly present in the screenshot, it is likely "
            "custom-drawn. A derived-value or local visual fallback would "
            "then be required."
        )

    if (
        hhp["status"]
        == "DIRECTLY ACCESSIBLE"
    ):
        lines.append(
            "Heart Health Average IS directly exposed and should be "
            "read directly."
        )
    else:
        lines.append(
            "Heart Health Average is NOT directly exposed as "
            "'Avg <number>' accessibility text. If it is visible in the "
            "screenshot, it is likely custom-drawn and should not be "
            "mathematically inferred without a documented equivalent."
        )

    return lines


# =====================================================================
# Main
# =====================================================================

def main():
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    driver = None
    report_lines = []

    try:
        driver = create_driver()

        open_insight(driver)

        date_text = selected_date_text(driver)

        print()
        print("=" * 68)
        print("CIRCUL INSIGHT CHART ACCESSIBILITY PROBE")
        print("=" * 68)
        print(
            "Selected Insight date: "
            f"{date_text or 'UNKNOWN'}"
        )
        print(
            "Output directory: "
            f"{OUTPUT_DIR.resolve()}"
        )

        results = {}

        for canonical_name, aliases in CARDS.items():
            print()
            print("=" * 68)
            print(
                f"LOCATING CARD: "
                f"{canonical_name}"
            )
            print("=" * 68)

            # Reset Insight before each independent card.
            open_insight(driver)

            found = locate_card(
                driver,
                aliases,
            )

            if not found:
                print(
                    f"ERROR: card not found: "
                    f"{canonical_name}"
                )
                results[canonical_name] = {
                    "status": "CARD NOT FOUND",
                }
                continue

            print(
                f"Found card: "
                f"{found['title']}"
            )

            # Refresh once at the exact located viewport so the saved subtree
            # corresponds to the current materialized hierarchy.
            refreshed = find_visible_card(
                driver,
                aliases,
            )

            if refreshed:
                found = refreshed

            records = card_node_records(
                found["card"]
            )

            save_card_artifacts(
                driver,
                canonical_name,
                found,
                records,
            )

            print(
                f"Card hierarchy nodes: "
                f"{len(records)}"
            )

            print_node_table(records)

            if canonical_name == "activity":
                result = detect_activity(records)

                print_detection(
                    "Activity chart percentages",
                    result,
                )

            elif canonical_name == "hrv":
                result = detect_hrv(records)

                print_detection(
                    "HRV Base",
                    result,
                )

            else:
                result = detect_heart_health(
                    records
                )

                print_detection(
                    "Heart Health Average",
                    result,
                )

            results[canonical_name] = result

        print()
        print("=" * 68)

        for line in interpretation_lines(
            results
        ):
            print(line)
            report_lines.append(line)

        report = {
            "selected_date": date_text,
            "results": results,
        }

        (
            OUTPUT_DIR
            / "probe_results.json"
        ).write_text(
            json.dumps(
                report,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        (
            OUTPUT_DIR
            / "probe_summary.txt"
        ).write_text(
            "\n".join(report_lines)
            + "\n",
            encoding="utf-8",
        )

        print()
        print(
            "Saved diagnostic files to: "
            f"{OUTPUT_DIR.resolve()}"
        )
        print(
            "Most useful files to send back:"
        )
        print(
            "  probe_results.json"
        )
        print(
            "  activity_card.xml"
        )
        print(
            "  hrv_card.xml"
        )
        print(
            "  heart_health_card.xml"
        )
        print(
            "  *_viewport.png"
        )

    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

        print()
        print("Appium session closed.")


if __name__ == "__main__":
    main()
