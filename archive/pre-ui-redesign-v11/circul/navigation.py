"""Shared bottom-tab navigation and Home/Daily Flow helpers.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import time
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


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


def open_home(driver):
    """
    Return to the CIRCUL Home tab and verify the stable Home content root.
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
                        "home_content"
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


def is_home(driver):
    """Return True only when the stable Home content root is present."""
    try:
        return bool(
            driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/home_content"
            )
        )
    except Exception:
        return False


def get_home_scroll_view(driver):
    """
    Return Home's real vertical ScrollView.

    The inspected Home hierarchy is:

        home_refresh
            -> android.widget.ScrollView  (scrollable=true)
                -> home_content           (scrollable=false)

    Binding gestures to this concrete ScrollView prevents Appium from
    accidentally operating a horizontal ViewPager / neighboring bottom tab.
    """
    candidates = driver.find_elements(
        AppiumBy.XPATH,
        '//android.widget.ScrollView['
        './/*[@resource-id="com.circul.zg29:id/home_content"]'
        ']'
    )

    for element in candidates:
        try:
            if element.is_displayed():
                return element
        except Exception:
            continue

    # Conservative fallback: start from the stable Home content root
    # and walk to its nearest ScrollView ancestor.
    roots = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/home_content"
    )

    for root in roots:
        try:
            element = root.find_element(
                AppiumBy.XPATH,
                "./ancestor::android.widget.ScrollView[1]"
            )

            if element.is_displayed():
                return element
        except Exception:
            continue

    return None


def safe_home_scroll(
    driver,
    direction,
    percent=0.55
):
    """
    Perform one vertical scroll on Home's concrete ScrollView.

    ``direction="up"`` moves Home toward its top.
    ``direction="down"`` moves Home toward lower cards.

    Returns True when the Home hierarchy visibly changed.  If Home is ever
    lost, the function restores Home and returns False instead of allowing
    HRV/Activity discovery to continue on Daily Flow or Insight.
    """
    if direction not in {"up", "down"}:
        raise ValueError(
            'Home scroll direction must be "up" or "down".'
        )

    if not is_home(driver):
        print(
            "WARNING: Not on Home before Home scroll. "
            "Restoring Home..."
        )
        open_home(driver)

    scroll_view = get_home_scroll_view(driver)

    if scroll_view is None:
        print(
            "WARNING: Home ScrollView could not be located. "
            "No Home scroll was performed."
        )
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

    except Exception as error:
        print(
            "Home vertical scroll failed:",
            type(error).__name__,
            error,
        )
        return False

    time.sleep(0.55)

    if not is_home(driver):
        print(
            f"WARNING: Home lost after {direction} scroll. "
            "Restoring Home..."
        )
        open_home(driver)
        return False

    after = driver.page_source
    return after != before


def reset_home_toward_top(driver):
    """
    Move Home to its top using only Home's concrete vertical ScrollView.

    This helper is intentionally called only after the current viewport has
    already been checked for the desired card.
    """
    if not is_home(driver):
        open_home(driver)

    no_move = 0

    for _ in range(10):
        moved = safe_home_scroll(
            driver,
            direction="up",
            percent=0.70,
        )

        if moved:
            no_move = 0
            continue

        no_move += 1

        if no_move >= 2:
            break
