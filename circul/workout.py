"""Workout discovery, per-workout detail extraction, and Activity return logic.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import time
from datetime import date, timedelta
from appium.webdriver.common.appiumby import AppiumBy

from .activity_navigation import get_activity_scroll_view, open_activity_detail, scroll_activity_to_top
from .calendar_utils import open_calendar, select_date
from .navigation import open_home
from .schemas import WORKOUT_DETAIL_FIELDS
from .ui_helpers import get_optional_text_by_id, parse_first_number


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
    Return visible clickable workout rows from Activity -> Workouts.

    This deliberately uses the same locator strategy that succeeded in
    the workout inspection run: find the structured workout title node
    and then take its nearest clickable ancestor.  Appium was not
    consistently returning direct RecyclerView children through the
    previous container-scoped XPath, even though they were present in
    page_source.

    The resource-id is used instead of matching the literal text
    "Auto detected", so other workout types can still be discovered.
    """

    cards = driver.find_elements(
        AppiumBy.XPATH,
        '//*[@resource-id="'
        'com.circul.zg29:id/'
        'operation_record_title"]'
        '/ancestor::*[@clickable="true"][1]'
    )

    if cards:
        return cards

    # Conservative fallback matching the exact inspection prototype.
    return driver.find_elements(
        AppiumBy.XPATH,
        '//*[@text="Auto detected"]'
        '/ancestor::*[@clickable="true"][1]'
    )


def _scroll_activity_down_for_workouts(
    driver,
    percent=0.45
):
    """
    Move the Activity page downward one step.

    Primary path targets operation_nested directly.  If Appium reports
    no hierarchy change, use a bounded center-screen gesture as a
    fallback.  The bounded gesture stays above the bottom navigation and
    was the most reliable behavior during workout inspection.

    Returns True when the visible hierarchy changed.
    """

    before = driver.page_source

    scroll_view = get_activity_scroll_view(
        driver
    )

    if scroll_view is not None:
        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId":
                        scroll_view.id,

                    "direction":
                        "down",

                    "percent":
                        percent
                }
            )

            time.sleep(0.5)

        except Exception:
            pass

    after = driver.page_source

    if after != before:
        return True

    # Fallback: a strictly vertical gesture inside the Activity content.
    try:
        driver.execute_script(
            "mobile: scrollGesture",
            {
                "left": 90,
                "top": 500,
                "width": 900,
                "height": 1450,
                "direction": "down",
                "percent": percent
            }
        )

        time.sleep(0.5)

    except Exception:
        return False

    return (
        driver.page_source
        != before
    )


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
    Continue downward from the current Activity viewport and collect
    every workout shown in the Workouts section.

    Important: extract_activity_current_date() normally finishes near
    the bottom of Activity once all 18 daily fields are found.  Do not
    reset to the top here; doing so made workout discovery less reliable
    and is unnecessary.
    """

    time.sleep(0.35)

    records = []
    seen = set()

    max_scrolls = 16
    workout_section_seen = False

    for scroll_number in range(
        max_scrolls + 1
    ):
        cards = (
            get_visible_activity_workout_cards(
                driver
            )
        )

        if cards:
            workout_section_seen = True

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

        # If the Workouts title is exposed, we know we are in the right
        # part of the Activity page even when the cards are just below
        # the current viewport.
        if driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "operation_record_rv_title"
        ):
            workout_section_seen = True

        print(
            f"Workout search viewport "
            f"{scroll_number + 1}: "
            f"visible cards={len(cards)}, "
            f"unique={len(records)}"
        )

        moved = (
            _scroll_activity_down_for_workouts(
                driver,
                percent=0.45
            )
        )

        if not moved:
            break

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

    if (
        workout_section_seen
        and not records
    ):
        print(
            "WARNING: Workouts section was visible, "
            "but no workout cards were parsed."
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
    """
    Re-find one previously discovered workout on Activity.

    First search from the current viewport, which is normally still near
    Workouts after discovery or after returning from a workout detail.
    If necessary, reset to the top and perform one full downward pass.
    """

    target_signature = (
        workout_summary_signature(
            summary
        )
    )

    def search_current_and_down(
        max_scrolls
    ):
        for _ in range(
            max_scrolls + 1
        ):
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

            if not _scroll_activity_down_for_workouts(
                driver,
                percent=0.45
            ):
                break

        return None

    # Fast path: we are usually already near the Workouts section.
    card = search_current_and_down(
        8
    )

    if card is not None:
        return card

    # Recovery path: start over from the top and scan the full page.
    scroll_activity_to_top(
        driver
    )

    time.sleep(0.35)

    return search_current_and_down(
        20
    )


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
