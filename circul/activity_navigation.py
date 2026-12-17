"""Activity-page navigation and vertical scrolling primitives.

Only entry navigation is hardened.  Activity detail scrolling below
``get_activity_scroll_view`` is preserved from the uploaded project.
"""

import re
import time
import xml.etree.ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy

from .insight import open_insight, scroll_insight_once, scroll_insight_to_top
from .navigation import open_home, reset_home_toward_top, safe_home_scroll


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
        print("Activity coordinate tap failed:", type(error).__name__, error)
        return False


def _wait_for_activity_detail(driver, timeout=7):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/operation_nested"):
                return True
            for title in driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/bar_start_text"):
                if str(title.text or "").strip() == "Activity":
                    return True
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/daily_flow_child_rv"):
                return False
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _visible_on_screen(node, height):
    b = _parse_bounds(node.attrib.get("bounds"))
    return bool(b and b["width"] > 0 and b["height"] > 0 and 0 <= b["cy"] <= height)


def _xml_activity_action(driver, root_resource_id):
    """Find Activity and its exact local More using page_source geometry.

    No WebElement ancestor axis is used.  This is important because the app's
    hierarchy visibly contains Activity/More while element-scoped ancestor
    queries can still return nothing under UIAutomator2.
    """
    try:
        root = ET.fromstring(driver.page_source)
    except Exception:
        return None

    screen_h = driver.get_window_size()["height"]
    parent = {child: node for node in root.iter() for child in node}
    scopes = [n for n in root.iter() if n.attrib.get("resource-id") == root_resource_id]
    if not scopes:
        return None
    scope = scopes[0]
    scope_nodes = set(scope.iter())

    labels = [
        n for n in scope.iter()
        if str(n.attrib.get("text") or "").strip().lower() == "activity"
        and _visible_on_screen(n, screen_h)
    ]

    for label in labels:
        lb = _parse_bounds(label.attrib.get("bounds"))
        current = label
        levels = 0

        while current is not None and current in scope_nodes and levels < 10:
            local_more = []
            for n in current.iter():
                if str(n.attrib.get("text") or "").strip().lower() != "more":
                    continue
                if not _visible_on_screen(n, screen_h):
                    continue
                b = _parse_bounds(n.attrib.get("bounds"))
                if not b or (lb and b["cy"] <= lb["cy"]):
                    continue
                local_more.append((b["cy"], n, b))

            if local_more:
                local_more.sort(key=lambda x: x[0])
                _, n, b = local_more[0]
                return {
                    "x": b["cx"], "y": b["cy"],
                    "kind": "Activity local More",
                    "bounds": n.attrib.get("bounds"),
                    "label_bounds": label.attrib.get("bounds"),
                }

            if str(current.attrib.get("clickable")).lower() == "true":
                b = _parse_bounds(current.attrib.get("bounds"))
                if b and b["width"] <= 1060 and 80 <= b["height"] <= 1200:
                    return {
                        "x": b["cx"], "y": b["cy"],
                        "kind": "Activity clickable card",
                        "bounds": current.attrib.get("bounds"),
                        "label_bounds": label.attrib.get("bounds"),
                    }

            if current is scope:
                break
            current = parent.get(current)
            levels += 1

    return None


def _try_activity_action(driver, action, source):
    if not action:
        return False
    print(
        f"Activity action detected on {source}: {action['kind']} "
        f"label={action['label_bounds']} target={action['bounds']} "
        f"tap=({action['x']},{action['y']})"
    )
    if not _tap_xy(driver, action["x"], action["y"]):
        return False
    if _wait_for_activity_detail(driver):
        print(f"Activity detail page opened from {source}.")
        time.sleep(2)
        return True
    print(f"Activity action on {source} did not open detail.")
    return False


def _open_activity_from_insight(driver):
    open_insight(driver)
    scroll_insight_to_top(driver)
    attempted = set()

    for viewport in range(12):
        action = _xml_activity_action(driver, "com.circul.zg29:id/insight_rv")
        if action:
            sig = (action["kind"], action["bounds"], action["label_bounds"])
            if sig not in attempted:
                attempted.add(sig)
                if _try_activity_action(driver, action, f"Insight viewport {viewport + 1}"):
                    return True
                open_insight(driver)

        moved = scroll_insight_once(driver, direction="down", percent=0.50)
        if not moved:
            break

    return False


def _open_activity_from_home(driver):
    open_home(driver)

    action = _xml_activity_action(driver, "com.circul.zg29:id/home_content")
    if _try_activity_action(driver, action, "current Home viewport"):
        return True
    if action:
        open_home(driver)

    reset_home_toward_top(driver)
    time.sleep(0.4)
    attempted = set()

    for viewport in range(12):
        action = _xml_activity_action(driver, "com.circul.zg29:id/home_content")
        if action:
            sig = (action["kind"], action["bounds"], action["label_bounds"])
            if sig not in attempted:
                attempted.add(sig)
                if _try_activity_action(driver, action, f"Home viewport {viewport + 1}"):
                    return True
                open_home(driver)

        print(f"Activity detail not opened yet. Scrolling Home down {viewport + 1}...")
        if not safe_home_scroll(driver, direction="down", percent=0.55):
            break

    return False


def open_activity_detail(driver):
    """Open Activity detail with XML-resolved coordinate tapping."""
    print("\nOpening Activity module...")

    # Insight is deterministic in the recorded hierarchy: Activity and its own
    # More row are both present inside insight_rv.
    if _open_activity_from_insight(driver):
        return

    print("Activity was not opened from Insight. Trying Home...")
    if _open_activity_from_home(driver):
        return

    raise RuntimeError("Activity detail page could not be opened from Insight or Home.")


def return_to_home_from_activity(driver):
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
    print("Returned to Home from Activity.")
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
