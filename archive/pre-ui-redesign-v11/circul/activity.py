"""Daily Activity extraction and Activity-phase orchestration.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import time

from .activity_navigation import get_activity_scroll_view, open_activity_detail, return_to_home_from_activity, scroll_activity_to_top
from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .navigation import open_home
from .schemas import ACTIVITY_TEMPLATE_FIELDS
from .ui_helpers import get_optional_text_by_id
from .workout import extract_workouts_current_date


ACTIVITY_RESOURCE_IDS = {
    # Top Activity summary
    "activity_burn":
        "tv_operation_burn",

    "total_steps":
        "tv_operation_step",

    "activity_time":
        "tv_operation_time",

    # Activity Data
    "activity_data_total_steps":
        "tv_operation_progress_step_count",

    "activity_data_activity_burn":
        "tv_operation_progress_burn_count",

    "walking_distance":
        "tv_operation_progress_distance_count",

    "total_burn":
        "tv_operation_progress_total_burn_count",

    "activity_data_activity_time":
        "tv_operation_progress_time_count",

    "average_heart_rate":
        "tv_operation_progress_ahr_count",

    # Activity Intensity
    "intensity_high":
        "tv_operation_burn_cal",

    "intensity_low":
        "tv_operation_burn_time",

    "intensity_activity_time":
        "tv_operation_burn_step",

    # Steps
    "steps_max":
        "operation_tv_step_call",

    "steps_lowest":
        "operation_tv_step_time",

    "steps":
        "operation_tv_step_count",

    # Heart Rate
    "heart_rate_average":
        "tv_pr_ave",

    "heart_rate_max":
        "tv_pr_max",

    "heart_rate_lowest":
        "tv_pr_min"
}


def empty_activity_record(
    target_date,
    status="No Data"
):
    record = {
        field: None
        for field in ACTIVITY_TEMPLATE_FIELDS
    }

    record[
        "date"
    ] = target_date.isoformat()

    record[
        "status"
    ] = status

    return record


def collect_current_activity_view(
    driver,
    record
):
    """
    Collect every requested Activity field currently exposed in the
    Android hierarchy.

    Raw values are deliberately preserved exactly as exposed by CIRCUL,
    e.g.:
        45kcal
        20min
        0.9miles
        62bpm

    This becomes the Activity portion of the Original dataset.
    """

    for (
        field,
        short_id
    ) in ACTIVITY_RESOURCE_IDS.items():

        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            + short_id
        )

        if value is not None:
            record[
                field
            ] = value


def extract_activity_current_date(
    driver,
    target_date
):
    """
    Extract the 18 requested Activity variables for the currently
    selected Activity date.
    """

    record = empty_activity_record(
        target_date,
        status="Pending"
    )

    scroll_activity_to_top(
        driver
    )

    collect_current_activity_view(
        driver,
        record
    )

    max_scrolls = 12

    for scroll_number in range(
        max_scrolls
    ):
        missing_fields = [
            field
            for field in ACTIVITY_RESOURCE_IDS
            if record.get(
                field
            ) in {
                None,
                ""
            }
        ]

        if not missing_fields:
            break

        scroll_view = get_activity_scroll_view(
            driver
        )

        if scroll_view is None:
            break

        before = driver.page_source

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

        time.sleep(0.55)

        # Always inspect the new viewport. Appium can return False on
        # the final gesture even when the screen actually moved.
        collect_current_activity_view(
            driver,
            record
        )

        after = driver.page_source

        print(
            f"Activity detail scroll "
            f"{scroll_number + 1}; "
            f"can_scroll_more="
            f"{can_scroll_more}"
        )

        if after == before:
            break

    collect_current_activity_view(
        driver,
        record
    )

    found_count = sum(
        1
        for field in ACTIVITY_RESOURCE_IDS
        if record.get(
            field
        )
        not in {
            None,
            ""
        }
    )

    if found_count == len(
        ACTIVITY_RESOURCE_IDS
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
        "\nActivity data extracted:"
    )

    for field in ACTIVITY_TEMPLATE_FIELDS:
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


def extract_all_activity_records(
    driver,
    wait
):
    """
    Activity phase.

    Workflow:
        Home
        -> Activity
        -> select each requested date
        -> extract daily Activity summary
        -> scroll to Workouts
        -> discover every workout
        -> open each workout and extract detail
        -> return Home

    Returns:
        activity_records,
        workout_summary_records,
        workout_detail_records
    """

    records = []
    workout_summaries = []
    workout_details = []

    print("\n")
    print("#" * 70)
    print(
        "STARTING ACTIVITY EXTRACTION PHASE"
    )
    print("#" * 70)

    open_home(
        driver
    )

    open_activity_detail(
        driver
    )

    try:
        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n" + "=" * 60)

            print(
                f"PROCESSING ACTIVITY DATE: "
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

            # Give the Activity values time to refresh.
            time.sleep(1.5)

            record = extract_activity_current_date(
                driver,
                target_date
            )

            records.append(
                record
            )

            (
                day_workout_summaries,
                day_workout_details
            ) = extract_workouts_current_date(
                driver,
                wait,
                target_date
            )

            workout_summaries.extend(
                day_workout_summaries
            )

            workout_details.extend(
                day_workout_details
            )

    finally:
        try:
            return_to_home_from_activity(
                driver
            )

        except Exception as error:
            print(
                "WARNING: Could not return "
                "to Home from Activity:",
                error
            )

    return (
        records,
        workout_summaries,
        workout_details
    )


def build_activity_error_records(
    error
):
    """
    If the entire Activity phase fails, preserve all earlier data and
    create one blank Activity row per requested date.
    """

    status = (
        "Activity phase failed: "
        f"{type(error).__name__}"
    )

    return [
        empty_activity_record(
            target_date,
            status=status
        )
        for target_date in date_range(
            START_DATE,
            END_DATE
        )
    ]
