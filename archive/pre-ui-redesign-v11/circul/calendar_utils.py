"""Date-range iteration and CIRCUL calendar selection.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import calendar
import time
from datetime import date, timedelta
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support import expected_conditions as EC


def date_range(start_date, end_date):
    if start_date > end_date:
        raise ValueError(
            "START_DATE cannot be after END_DATE."
        )

    current = start_date

    while current <= end_date:
        yield current
        current += timedelta(days=1)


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


def _expected_month_height(target_date):
    """Return the expected visible month-grid height on the Pixel 7 emulator."""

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

    # Existing project calibration: one calendar row is ~144 px.
    expected_height = (
        expected_rows * 144
    )

    return expected_rows, expected_height


def _find_target_month_elements(
    driver,
    target_date
):
    """Re-find the target month title/container after each calendar scroll."""

    month_name = target_date.strftime(
        "%B %Y"
    )

    titles = driver.find_elements(
        AppiumBy.XPATH,
        f'//android.widget.TextView'
        f'[@text="{month_name}"]'
    )

    containers = driver.find_elements(
        AppiumBy.XPATH,
        f'//android.widget.TextView'
        f'[@text="{month_name}"]'
        '/following-sibling::'
        'android.widget.FrameLayout'
        '[@resource-id="'
        'com.circul.zg29:id/'
        'month_container"]'
    )

    if not titles or not containers:
        return None, None

    return titles[0], containers[0]


def _get_calendar_scroll_target(
    driver,
    month_title=None
):
    """
    Find the calendar's vertical scrollable container.

    Prefer the target month's own scrollable ancestor.  If Android's
    hierarchy flattens that relationship, fall back to the largest
    visible scrollable element on the current calendar screen.
    """

    if month_title is not None:
        try:
            ancestors = month_title.find_elements(
                AppiumBy.XPATH,
                './ancestor::*[@scrollable="true"][1]'
            )

            if ancestors:
                return ancestors[0]

        except Exception:
            pass

    candidates = driver.find_elements(
        AppiumBy.XPATH,
        '//*[@scrollable="true"]'
    )

    best = None
    best_area = -1

    for element in candidates:
        try:
            rect = element.rect
            area = (
                rect.get("width", 0)
                * rect.get("height", 0)
            )

            if area > best_area:
                best = element
                best_area = area

        except Exception:
            continue

    return best


def _scroll_calendar_toward_month(
    driver,
    direction,
    month_title=None
):
    """
    Move the calendar one controlled step.

    direction="down" means reveal later/lower calendar content.
    direction="up" means reveal earlier/upper calendar content.
    """

    before = driver.page_source

    scroll_target = _get_calendar_scroll_target(
        driver,
        month_title
    )

    if scroll_target is not None:
        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId":
                        scroll_target.id,

                    "direction":
                        direction,

                    "percent":
                        0.58
                }
            )

            time.sleep(0.55)

            if driver.page_source != before:
                return True

        except Exception:
            pass

    # Fallback: bounded finger swipe inside the calendar content area.
    # To scroll the content down (toward later months), the finger swipes up.
    try:
        size = driver.get_window_size()

        swipe_direction = (
            "up"
            if direction == "down"
            else "down"
        )

        driver.execute_script(
            "mobile: swipeGesture",
            {
                "left":
                    int(size["width"] * 0.08),

                "top":
                    int(size["height"] * 0.18),

                "width":
                    int(size["width"] * 0.84),

                "height":
                    int(size["height"] * 0.68),

                "direction":
                    swipe_direction,

                "percent":
                    0.62
            }
        )

        time.sleep(0.55)

    except Exception:
        return False

    return (
        driver.page_source
        != before
    )


def bring_month_fully_into_view(
    driver,
    wait,
    target_date,
    expected_height
):
    """
    Ensure the complete target month grid is visible before coordinate
    calculation.

    CIRCUL's calendar remembers its vertical position.  A month title can
    therefore be present in the Android hierarchy while its month grid is
    almost entirely below/above the viewport (for example height=5 px).
    The old code treated that as fatal.  Here we re-center the target month
    first, then retain the original full-month safety validation.
    """

    screen_height = driver.get_window_size()[
        "height"
    ]

    tolerance = 20

    for attempt in range(14):
        month_title, month_container = (
            _find_target_month_elements(
                driver,
                target_date
            )
        )

        if month_title is None or month_container is None:
            # Let the original explicit finder produce a useful error if
            # the target month truly disappeared from the hierarchy.
            month_container = find_month_container(
                driver,
                wait,
                target_date
            )

            month_title, month_container = (
                _find_target_month_elements(
                    driver,
                    target_date
                )
            )

        if month_title is None or month_container is None:
            break

        title_rect = month_title.rect
        rect = month_container.rect

        print(
            f"Calendar positioning attempt {attempt + 1}: "
            f"title_y={title_rect['y']}, "
            f"month_y={rect['y']}, "
            f"visible_height={rect['height']}px"
        )

        month_bottom = (
            rect["y"] + rect["height"]
        )

        # The height check is the important one because Android clips an
        # off-screen FrameLayout's reported rectangle to the visible area.
        if (
            rect["height"]
            >= expected_height - tolerance
            and rect["y"] >= 0
            and month_bottom <= screen_height
        ):
            print(
                "Target month is fully visible."
            )
            return month_container

        title_center_y = (
            title_rect["y"]
            + title_rect["height"] / 2
        )

        # If the month is at/below the lower half, reveal later/lower
        # calendar content so the target month moves upward on screen.
        # If it is clipped near the top, do the opposite.
        if (
            title_center_y
            > screen_height * 0.52
            or rect["y"]
            > screen_height * 0.52
        ):
            direction = "down"
        else:
            direction = "up"

        print(
            f"Target month is partially visible; "
            f"scrolling calendar {direction}..."
        )

        moved = _scroll_calendar_toward_month(
            driver,
            direction,
            month_title
        )

        if not moved:
            print(
                "Calendar hierarchy did not move on this attempt."
            )

    # Re-find one final time so the caller receives the newest geometry.
    _, month_container = _find_target_month_elements(
        driver,
        target_date
    )

    if month_container is None:
        month_container = find_month_container(
            driver,
            wait,
            target_date
        )

    return month_container


def select_date(
    driver,
    wait,
    target_date
):
    # First locate the month.  It may be only partially visible because
    # CIRCUL remembers the calendar's previous scroll position.
    month_container = (
        find_month_container(
            driver,
            wait,
            target_date
        )
    )

    expected_rows, expected_height = (
        _expected_month_height(
            target_date
        )
    )

    print(
        f"Expected calendar rows: "
        f"{expected_rows}"
    )

    print(
        f"Expected full month height: "
        f"{expected_height}px"
    )

    # If the month is clipped, reposition the calendar instead of failing
    # immediately.  This is the key fix for cases such as October 2026
    # appearing at y≈2332 with only a few pixels of its grid visible.
    if (
        month_container.rect["height"]
        < expected_height - 20
    ):
        print(
            "Target month is only partially visible. "
            "Repositioning calendar before date selection..."
        )

        month_container = (
            bring_month_fully_into_view(
                driver,
                wait,
                target_date,
                expected_height
            )
        )

    rect = month_container.rect

    print(
        f"Actual visible month height after positioning: "
        f"{rect['height']}px"
    )

    # Keep the original safety rule: never calculate a day coordinate from
    # a clipped month grid.
    if (
        rect["height"]
        < expected_height - 20
    ):
        raise RuntimeError(
            "Target month is still partially off-screen "
            "after automatic calendar repositioning. "
            f"Expected about {expected_height}px "
            f"for {expected_rows} rows, "
            f"but only {rect['height']}px "
            f"is visible."
        )

    x, y = calculate_day_position(
        target_date,
        rect
    )

    screen = driver.get_window_size()

    if not (
        0 <= x < screen["width"]
        and 0 <= y < screen["height"]
    ):
        raise RuntimeError(
            "Calculated calendar click position is outside "
            f"the screen: ({x}, {y}), "
            f"screen={screen['width']}x{screen['height']}."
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
