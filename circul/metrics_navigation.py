"""Navigation helpers for the redesigned CIRCUL Metrics tab.

This module is intentionally additive.  It does not replace the legacy
Daily Flow / Insight navigation code.  The December 2026 CIRCUL redesign keeps
several old resource IDs (notably ``tab_daily_flow_linear`` and ``insight_rv``)
while changing their visible meaning to the new Metrics tab/feed.

The helpers below use the visible Metrics label + current hierarchy rather than
assuming the old Daily Flow semantics.
"""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


METRICS_TAB_ID = "com.circul.zg29:id/tab_daily_flow_linear"
METRICS_TAB_TEXT_ID = "com.circul.zg29:id/tab_daily_flow_tv"
METRICS_ROOT_ID = "com.circul.zg29:id/insight_rv"
BAR_TITLE_ID = "com.circul.zg29:id/bar_start_text"

MODULE_ALIASES = {
    "sleep": ("Sleep",),
    "activity": ("Activity",),
    "body_energy": ("Body Energy",),
    "hrv": ("HRV", "HRV(SDNN)", "HRV (SDNN)", "HRV(RMSSD)", "HRV (RMSSD)"),
    "sleep_apnea": ("Sleep Apnea", "Sleep apnea"),
}

_DETAIL_TITLES = {
    "sleep": {"Detail Sleep Information"},
    "sleep_apnea": {"Detail Sleep Information"},
    "activity": {"Activity"},
    "body_energy": {"Body Energy"},
    "hrv": {"Detail HRV Information"},
}

_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def _parse_bounds(value):
    match = _BOUNDS_RE.fullmatch(str(value or "").strip())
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
        "cx": (x1 + x2) // 2,
        "cy": (y1 + y2) // 2,
    }


def _norm(value):
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()


def _parse_root(driver):
    try:
        return ET.fromstring(driver.page_source)
    except Exception:
        return None


def _is_visible_node(node, screen_h):
    b = _parse_bounds(node.attrib.get("bounds"))
    return bool(b and b["width"] > 0 and b["height"] > 0 and 0 <= b["cy"] <= screen_h)


def is_metrics_page(driver):
    """Return True when the redesigned Metrics feed is currently displayed."""
    try:
        labels = driver.find_elements(AppiumBy.ID, METRICS_TAB_TEXT_ID)
        if labels:
            text = str(labels[0].text or "").strip()
            if text and _norm(text) != "metrics":
                return False
        return bool(driver.find_elements(AppiumBy.ID, METRICS_ROOT_ID))
    except Exception:
        return False


def open_metrics(driver, timeout=10):
    """Open the new bottom Metrics tab, recovering from child detail pages."""
    for attempt in range(7):
        tabs = driver.find_elements(AppiumBy.ID, METRICS_TAB_ID)
        if tabs:
            tabs[0].click()
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((AppiumBy.ID, METRICS_ROOT_ID))
            )
            time.sleep(0.8)
            if is_metrics_page(driver):
                print("Metrics opened.")
                return

        if attempt < 6:
            try:
                driver.back()
            except Exception:
                pass
            time.sleep(0.6)

    raise RuntimeError("Could not navigate to the redesigned Metrics tab.")


def get_metrics_scroll_view(driver):
    """Return the largest visible vertical ScrollView used by the Metrics feed."""
    candidates = []
    for class_name in (
        "android.widget.ScrollView",
        "androidx.recyclerview.widget.RecyclerView",
        "android.widget.ListView",
    ):
        for element in driver.find_elements(AppiumBy.CLASS_NAME, class_name):
            try:
                if not element.is_displayed():
                    continue
                r = element.rect
                area = r["width"] * r["height"]
                if area > 0:
                    candidates.append((area, element))
            except Exception:
                continue

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def scroll_metrics_once(driver, direction="down", percent=0.30):
    if direction not in {"up", "down"}:
        raise ValueError('direction must be "up" or "down"')

    container = get_metrics_scroll_view(driver)
    if container is None:
        return False

    before = driver.page_source
    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "elementId": container.id,
                "direction": direction,
                "percent": percent,
            },
        )
    except Exception:
        try:
            r = container.rect
            driver.execute_script(
                "mobile: swipeGesture",
                {
                    "left": r["x"],
                    "top": r["y"],
                    "width": r["width"],
                    "height": r["height"],
                    "direction": "up" if direction == "down" else "down",
                    "percent": min(max(percent, 0.20), 0.80),
                },
            )
        except Exception:
            return False

    time.sleep(0.45)
    return driver.page_source != before


def scroll_metrics_to_top(driver):
    no_move = 0
    for _ in range(24):
        moved = scroll_metrics_once(driver, direction="up", percent=0.80)
        if moved:
            no_move = 0
        else:
            no_move += 1
            if no_move >= 2:
                break


def _parent_map(root):
    return {child: parent for parent in root.iter() for child in parent}


def _top_metrics_card(node, parents):
    """Return the clickable FrameLayout whose direct parent is insight_rv."""
    current = node
    fallback = None
    while current is not None:
        if (
            current.tag == "android.widget.FrameLayout"
            and str(current.attrib.get("clickable", "false")).lower() == "true"
        ):
            fallback = current
            parent = parents.get(current)
            if parent is not None and parent.attrib.get("resource-id") == METRICS_ROOT_ID:
                return current
        current = parents.get(current)
    return fallback


def _click_target_bounds(node, parents, stop_node):
    """Prefer a clickable ancestor inside one card; otherwise use node bounds."""
    current = node
    while current is not None:
        b = _parse_bounds(current.attrib.get("bounds"))
        if str(current.attrib.get("clickable", "false")).lower() == "true" and b:
            return b
        if current is stop_node:
            break
        current = parents.get(current)
    return _parse_bounds(node.attrib.get("bounds"))


def _find_module_action_in_xml(driver, aliases):
    """Resolve the action inside the *same* Metrics card as the module title.

    V2.0 walked up through broad ancestors and could accidentally pair the Sleep
    title with a different card's More button.  The redesigned feed still uses
    clickable FrameLayout cards directly under ``insight_rv``; constrain every
    lookup to that exact card.
    """
    root = _parse_root(driver)
    if root is None:
        return None

    screen_h = driver.get_window_size()["height"]
    parents = _parent_map(root)
    alias_keys = {_norm(a) for a in aliases}

    scopes = [n for n in root.iter() if n.attrib.get("resource-id") == METRICS_ROOT_ID]
    scope = scopes[0] if scopes else root

    for label in scope.iter():
        if _norm(label.attrib.get("text")) not in alias_keys:
            continue
        if not _is_visible_node(label, screen_h):
            continue

        card = _top_metrics_card(label, parents)
        if card is None:
            continue

        cb = _parse_bounds(card.attrib.get("bounds"))
        if not cb or cb["cy"] < 0 or cb["cy"] > screen_h:
            continue

        lb = _parse_bounds(label.attrib.get("bounds"))

        # Prefer this card's own More control.  Resolve the clickable parent of
        # the text because the TextView itself is often not clickable.
        local_more = []
        for node in card.iter():
            if _norm(node.attrib.get("text")) != "more":
                continue
            if not _is_visible_node(node, screen_h):
                continue
            b = _click_target_bounds(node, parents, card)
            if not b:
                continue
            if lb and b["cy"] <= lb["cy"]:
                continue
            local_more.append((b["cy"], b, node))

        if local_more:
            local_more.sort(key=lambda item: item[0])
            _, b, node = local_more[0]
            return {
                "x": b["cx"],
                "y": b["cy"],
                "kind": "card-local More",
                "module_text": str(label.attrib.get("text") or ""),
                "bounds": node.attrib.get("bounds"),
                "card_bounds": card.attrib.get("bounds"),
            }

        # HRV and some future cards navigate when the card itself is tapped and
        # expose no More control.
        return {
            "x": cb["cx"],
            "y": cb["cy"],
            "kind": "module card",
            "module_text": str(label.attrib.get("text") or ""),
            "bounds": card.attrib.get("bounds"),
            "card_bounds": card.attrib.get("bounds"),
        }

    return None

def _tap(driver, x, y):
    driver.execute_script("mobile: clickGesture", {"x": int(x), "y": int(y)})


def _detail_open(driver, module):
    """Recognize both legacy detail pages and the Dec-2026 module pages."""
    expected = _DETAIL_TITLES.get(module, set())
    try:
        titles = []
        for element in driver.find_elements(AppiumBy.ID, BAR_TITLE_ID):
            title = str(element.text or "").strip()
            if title:
                titles.append(title)
                if title in expected:
                    return True

        if module == "activity":
            return (
                "Activity" in titles
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/operation_nested"))
            )

        if module == "sleep":
            return (
                "Sleep" in titles
                or "Detail Sleep Information" in titles
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/state_detail"))
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/sleep_nested"))
            )

        if module == "sleep_apnea":
            return (
                "Sleep Apnea" in titles
                or "Detail Sleep Information" in titles
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/state_detail"))
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/sleep_nested"))
            )

        if module == "hrv":
            # Legacy deep HRV detail.
            if "Detail HRV Information" in titles:
                return True
            if driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/sleep_hrv_nested"):
                return True
            # Dec-2026 Metrics HRV page: title is simply HRV and the page uses
            # total_current_value / Day-Week-Month resources.
            if "HRV" in titles and (
                driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/total_current_value")
                or driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/total_detail_day")
            ):
                return True
            return False

        if module == "body_energy":
            return (
                "Body Energy" in titles
                or bool(driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/max_energy"))
            )
    except Exception:
        return False

    return False

def open_metrics_module_detail(driver, module, max_scrolls=28, timeout=8):
    """Open a module detail page from the redesigned Metrics feed.

    Supported aliases: sleep, activity, body_energy, hrv, sleep_apnea.
    """
    if module not in MODULE_ALIASES:
        raise ValueError(f"Unsupported Metrics module: {module}")

    open_metrics(driver)
    scroll_metrics_to_top(driver)
    aliases = MODULE_ALIASES[module]

    stagnant = 0
    for viewport in range(max_scrolls + 1):
        action = _find_module_action_in_xml(driver, aliases)
        if action:
            # Body Energy is often first discovered while only the top of its
            # card is visible above the fixed bottom navigation bar.  Tapping
            # the card centre in that state is intermittent because the centre
            # can fall inside/behind the bottom navigation area.  Do not tap a
            # partially exposed Body Energy card; scroll it into a safe area
            # and resolve the action again.
            if module == "body_energy":
                screen_h = driver.get_window_size()["height"]
                safe_bottom = screen_h - 330
                card_bounds = _parse_bounds(action.get("card_bounds"))
                action_y = int(action.get("y", 0) or 0)
                card_too_low = bool(
                    card_bounds
                    and (
                        card_bounds["y2"] > safe_bottom
                        or card_bounds["cy"] > safe_bottom
                    )
                )
                action_too_low = action_y > safe_bottom

                if card_too_low or action_too_low:
                    print(
                        "Metrics body_energy: card is only partially visible "
                        f"near bottom (card={action.get('card_bounds')}); "
                        "scrolling before tap."
                    )
                    before_scroll = driver.page_source
                    moved = scroll_metrics_once(
                        driver, direction="down", percent=0.20
                    )
                    after_scroll = driver.page_source
                    if moved and after_scroll != before_scroll:
                        stagnant = 0
                        continue

            print(
                f"Metrics {module}: {action['kind']} via "
                f"{action['module_text']} at {action['bounds']}"
            )
            before = driver.page_source
            _tap(driver, action["x"], action["y"])

            deadline = time.time() + timeout
            while time.time() < deadline:
                if _detail_open(driver, module):
                    print(f"Metrics {module} detail opened.")
                    time.sleep(0.6)
                    return True
                if not is_metrics_page(driver):
                    # Child page may render its identifying resource slightly late.
                    time.sleep(0.25)
                    continue
                time.sleep(0.2)

            # If the hierarchy changed but we stayed on Metrics, the card may have
            # expanded inline.  This is not the current Dec-2026 behavior, so keep
            # scanning instead of treating it as a detail page.
            try:
                after = driver.page_source
            except Exception:
                after = ""
            if before != after and is_metrics_page(driver):
                print(f"Metrics {module}: hierarchy changed but no detail page detected.")

        before = driver.page_source
        moved = scroll_metrics_once(driver, direction="down", percent=0.22)
        after = driver.page_source

        if moved and after != before:
            stagnant = 0
        else:
            stagnant += 1
            if stagnant >= 2:
                break

    raise RuntimeError(f"Could not open {module} detail from Metrics.")


def return_to_metrics(driver):
    """Return from one module detail page to the Metrics feed."""
    for _ in range(6):
        if is_metrics_page(driver):
            return

        back_buttons = driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/bar_back")
        try:
            if back_buttons:
                back_buttons[0].click()
            else:
                driver.back()
        except Exception:
            try:
                driver.back()
            except Exception:
                pass
        time.sleep(0.6)

    open_metrics(driver)

# ---------------------------------------------------------------------------
# Metrics V2.2: expandable-module / generic sub-metric detail navigation
# ---------------------------------------------------------------------------

SLIDE_TITLE_ID = "com.circul.zg29:id/insight_slide_title"
SLIDE_VALUE_ID = "com.circul.zg29:id/insight_slide_value"


def _find_module_card_in_xml(driver, aliases):
    """Return the visible Metrics card containing one exact module header."""
    root = _parse_root(driver)
    if root is None:
        return None

    screen_h = driver.get_window_size()["height"]
    parents = _parent_map(root)
    alias_keys = {_norm(a) for a in aliases}
    scopes = [n for n in root.iter() if n.attrib.get("resource-id") == METRICS_ROOT_ID]
    scope = scopes[0] if scopes else root

    for label in scope.iter():
        if _norm(label.attrib.get("text")) not in alias_keys:
            continue
        if not _is_visible_node(label, screen_h):
            continue
        card = _top_metrics_card(label, parents)
        if card is None:
            continue
        return {
            "root": root,
            "parents": parents,
            "label": label,
            "card": card,
            "card_bounds": _parse_bounds(card.attrib.get("bounds")),
        }
    return None


def _card_has_slide_rows(card):
    return any(
        node.attrib.get("resource-id") == SLIDE_TITLE_ID
        and str(node.attrib.get("text") or "").strip()
        for node in card.iter()
    )


def _card_control_bounds(card, parents, control_text):
    wanted = _norm(control_text)
    choices = []
    for node in card.iter():
        if _norm(node.attrib.get("text")) != wanted:
            continue
        b = _click_target_bounds(node, parents, card)
        if b:
            choices.append((b["cy"], b))
    if not choices:
        return None
    choices.sort(key=lambda item: item[0])
    return choices[0][1]


def expand_metrics_module(driver, module, max_scrolls=28, timeout=6):
    """Expand one Metrics card without ever tapping the whole card.

    Sleep is the important Dec-2026 case: its More control expands a list of
    sub-metrics (Awake time, REM time, HRV, Avg HR, ...).  Tapping the entire
    expanded card can accidentally open whichever child row happens to sit at
    the card centre, so V2.2 deliberately uses only the card-local More control.
    """
    if module not in MODULE_ALIASES:
        raise ValueError(f"Unsupported Metrics module: {module}")

    open_metrics(driver)
    scroll_metrics_to_top(driver)
    aliases = MODULE_ALIASES[module]
    stagnant = 0

    for _ in range(max_scrolls + 1):
        info = _find_module_card_in_xml(driver, aliases)
        if info:
            card = info["card"]
            parents = info["parents"]

            if _card_has_slide_rows(card):
                return True

            if _card_control_bounds(card, parents, "Collapse"):
                return True

            more = _card_control_bounds(card, parents, "More")
            if more:
                before = driver.page_source
                _tap(driver, more["cx"], more["cy"])
                deadline = time.time() + timeout
                while time.time() < deadline:
                    if not is_metrics_page(driver):
                        # A real child page is not an expansion. Recover rather
                        # than treating it as success.
                        return_to_metrics(driver)
                        break

                    refreshed = _find_module_card_in_xml(driver, aliases)
                    if refreshed:
                        if _card_has_slide_rows(refreshed["card"]):
                            time.sleep(0.35)
                            return True
                        if _card_control_bounds(
                            refreshed["card"], refreshed["parents"], "Collapse"
                        ):
                            time.sleep(0.35)
                            return True

                    try:
                        after = driver.page_source
                    except Exception:
                        after = ""
                    if before and after and before != after:
                        # Expansion may put rows just below the viewport.  The
                        # changed Metrics hierarchy is enough to start row scan.
                        time.sleep(0.35)
                        return True
                    time.sleep(0.2)

        before = driver.page_source
        moved = scroll_metrics_once(driver, direction="down", percent=0.18)
        after = driver.page_source
        if moved and before != after:
            stagnant = 0
        else:
            stagnant += 1
            if stagnant >= 2:
                break

    raise RuntimeError(f"Could not expand {module} card on Metrics.")


def _generic_metric_detail_open(driver, expected_label=None):
    """Recognize the repeated Day/Week/Month metric detail template."""
    try:
        current = driver.find_elements(
            AppiumBy.ID, "com.circul.zg29:id/total_current_value"
        )
        day = driver.find_elements(
            AppiumBy.ID, "com.circul.zg29:id/total_detail_day"
        )
        if not (current and day):
            return False

        if expected_label:
            titles = driver.find_elements(AppiumBy.ID, BAR_TITLE_ID)
            if titles:
                actual = _norm(titles[0].text)
                expected = _norm(expected_label)
                # Exact is preferred; a containment fallback handles cosmetic
                # variants such as SpO2 / Avg SpO2.
                if actual and actual != expected and actual not in expected and expected not in actual:
                    return False
        return True
    except Exception:
        return False


def _find_submetric_action_in_xml(driver, expected_label):
    """Find one expanded insight_slide_title and its nearest row action."""
    root = _parse_root(driver)
    if root is None:
        return None
    parents = _parent_map(root)
    screen_h = driver.get_window_size()["height"]
    wanted = _norm(expected_label)

    for node in root.iter():
        if node.attrib.get("resource-id") != SLIDE_TITLE_ID:
            continue
        if _norm(node.attrib.get("text")) != wanted:
            continue
        if not _is_visible_node(node, screen_h):
            continue

        # Prefer the nearest compact clickable ancestor (the metric row), never
        # a huge card container.  If CIRCUL does not mark the row clickable,
        # tapping the title itself still dispatches to the parent on current UI.
        current = node
        while current is not None:
            b = _parse_bounds(current.attrib.get("bounds"))
            if (
                str(current.attrib.get("clickable", "false")).lower() == "true"
                and b
                and b["height"] <= 320
            ):
                return {
                    "x": b["cx"],
                    "y": b["cy"],
                    "bounds": current.attrib.get("bounds"),
                    "kind": "clickable submetric row",
                }
            current = parents.get(current)

        b = _parse_bounds(node.attrib.get("bounds"))
        if b:
            return {
                "x": b["cx"],
                "y": b["cy"],
                "bounds": node.attrib.get("bounds"),
                "kind": "submetric label",
            }
    return None


def open_metrics_submetric_detail(
    driver,
    module,
    submetric_label,
    max_scrolls=30,
    timeout=7,
):
    """Expand a module and open one repeated sub-metric detail page."""
    expand_metrics_module(driver, module)

    stagnant = 0
    for viewport in range(max_scrolls + 1):
        action = _find_submetric_action_in_xml(driver, submetric_label)
        if action:
            print(
                f"Metrics {module} submetric {submetric_label}: "
                f"{action['kind']} at {action['bounds']}"
            )
            _tap(driver, action["x"], action["y"])

            deadline = time.time() + timeout
            while time.time() < deadline:
                if _generic_metric_detail_open(driver, submetric_label):
                    print(f"Metrics {submetric_label} generic detail opened.")
                    time.sleep(0.35)
                    return True
                time.sleep(0.2)

            # Wrong child page or no navigation: recover to Metrics before a
            # clean retry/diagnostic rather than clicking arbitrary descendants.
            if not is_metrics_page(driver):
                return_to_metrics(driver)
                raise RuntimeError(
                    f"Opened an unexpected child page for {submetric_label}."
                )

        before = driver.page_source
        moved = scroll_metrics_once(driver, direction="down", percent=0.16)
        after = driver.page_source
        if moved and before != after:
            stagnant = 0
        else:
            stagnant += 1
            if stagnant >= 2:
                break

    raise RuntimeError(
        f"Could not open submetric detail {submetric_label!r} from {module}."
    )

# ---------------------------------------------------------------------------
# Metrics V3 strict module-card navigation
# ---------------------------------------------------------------------------

def _strict_module_page_open(driver, module):
    """Verify the actual child page opened from the module card.

    This intentionally does not treat an inline expansion or a hierarchy
    change as success.
    """
    try:
        titles = [
            str(element.text or "").strip()
            for element in driver.find_elements(AppiumBy.ID, BAR_TITLE_ID)
            if str(element.text or "").strip()
        ]

        if module == "sleep":
            # User-validated required destination.
            return "Detail Sleep Information" in titles

        if module == "activity":
            return (
                "Activity" in titles
                and bool(
                    driver.find_elements(
                        AppiumBy.ID,
                        "com.circul.zg29:id/operation_nested",
                    )
                )
            )

        if module == "hrv":
            # CIRCUL has used two legitimate HRV detail layouts.
            legacy = (
                "Detail HRV Information" in titles
                and bool(
                    driver.find_elements(
                        AppiumBy.ID,
                        "com.circul.zg29:id/sleep_hrv_nested",
                    )
                )
            )
            generic = (
                "HRV" in titles
                and bool(
                    driver.find_elements(
                        AppiumBy.ID,
                        "com.circul.zg29:id/total_current_value",
                    )
                )
                and bool(
                    driver.find_elements(
                        AppiumBy.ID,
                        "com.circul.zg29:id/total_detail_day",
                    )
                )
            )
            return legacy or generic
    except Exception:
        return False

    return False


def _strict_current_title(driver):
    try:
        titles = driver.find_elements(AppiumBy.ID, BAR_TITLE_ID)
        if titles:
            return str(titles[0].text or "").strip() or None
    except Exception:
        pass
    return None


def open_metrics_module_card_detail(driver, module, max_scrolls=30, timeout=9):
    """Click the ACTUAL Metrics module card, never its local More/sub-metric.

    V3 uses this for Sleep, Activity and standalone HRV.

    Sleep success is *only* ``Detail Sleep Information``.
    HRV success is *only* a child page opened from the standalone HRV module.
    A changed Metrics hierarchy is not accepted as success.
    """
    if module not in {"sleep", "activity", "hrv"}:
        raise ValueError(
            "Strict card navigation is only for sleep/activity/hrv; "
            f"got {module!r}."
        )

    open_metrics(driver)
    scroll_metrics_to_top(driver)
    aliases = MODULE_ALIASES[module]
    stagnant = 0

    for viewport in range(max_scrolls + 1):
        info = _find_module_card_in_xml(driver, aliases)
        if info:
            label_bounds = _parse_bounds(info["label"].attrib.get("bounds"))
            card_bounds = info.get("card_bounds")
            screen_h = driver.get_window_size()["height"]
            safe_bottom = screen_h - 260

            # If only the bottom edge of the card/title is visible, first move
            # it above the fixed bottom navigation so the tap cannot be stolen.
            if (
                label_bounds
                and label_bounds["cy"] > safe_bottom
            ):
                before = driver.page_source
                moved = scroll_metrics_once(
                    driver, direction="down", percent=0.18
                )
                after = driver.page_source
                if moved and before != after:
                    stagnant = 0
                    continue

            # Tap the module HEADER area, not More and not a child row.
            if label_bounds:
                tap_x = label_bounds["cx"]
                tap_y = label_bounds["cy"]
                tap_bounds = info["label"].attrib.get("bounds")
            elif card_bounds:
                tap_x = card_bounds["cx"]
                tap_y = max(
                    card_bounds["y1"] + 90,
                    min(card_bounds["cy"], card_bounds["y1"] + 220),
                )
                tap_bounds = info["card"].attrib.get("bounds")
            else:
                raise RuntimeError(
                    f"Metrics {module} card was found without tappable bounds."
                )

            print(
                f"Metrics {module}: clicking MODULE HEADER "
                f"{info['label'].attrib.get('text')!r} at {tap_bounds}"
            )
            before = driver.page_source
            _tap(driver, tap_x, tap_y)

            deadline = time.time() + timeout
            while time.time() < deadline:
                if _strict_module_page_open(driver, module):
                    title = _strict_current_title(driver)
                    print(
                        f"Metrics {module}: VERIFIED child page opened "
                        f"(title={title!r})."
                    )
                    time.sleep(0.5)
                    return True
                time.sleep(0.2)

            # Never call an inline expansion a successful detail page.
            if is_metrics_page(driver):
                after = driver.page_source
                if after != before:
                    print(
                        f"Metrics {module}: module-header tap changed the "
                        "Metrics hierarchy but did NOT open the required page."
                    )
            else:
                wrong_title = _strict_current_title(driver)
                # Recover only so a clean retry is possible, but report the
                # wrong page rather than silently accepting it.
                return_to_metrics(driver)
                raise RuntimeError(
                    f"Metrics {module} opened an unexpected child page "
                    f"(title={wrong_title!r})."
                )

        before = driver.page_source
        moved = scroll_metrics_once(
            driver, direction="down", percent=0.20
        )
        after = driver.page_source

        if moved and before != after:
            stagnant = 0
        else:
            stagnant += 1
            if stagnant >= 2:
                break

    expected = {
        "sleep": "Detail Sleep Information",
        "activity": "Activity",
        "hrv": "standalone HRV detail",
    }[module]
    raise RuntimeError(
        f"Could not open {expected} by clicking the Metrics {module} module."
    )

