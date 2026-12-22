"""Excel construction, grouped headers, styling, and Workout Detail sheet.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import copy
import pandas as pd
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from .activity import empty_activity_record
from .abnormal_values import ABNORMAL_VALUE_FIELDS, ABNORMAL_VALUE_HEADERS
from .calendar_utils import date_range
from .config import END_DATE, OUTPUT_FILE, START_DATE
from .conversion import build_converted_activity_records, build_converted_body_energy_records, build_converted_bp_records, build_converted_heart_health_records, build_converted_hrv_records, build_daily_sleep_export_records, convert_sleep_rows_for_analysis, duration_to_minutes, parse_numeric_value
from .data_verification import DATA_VERIFICATION_HEADERS, DISCREPANCY_STATUSES, verification_summary
from .insight import empty_body_energy_record, empty_heart_health_record
from .insight_all import INSIGHT_ALL_FIELDS, INSIGHT_ALL_HEADERS
from .schemas import ACTIVITY_TEMPLATE_FIELDS, BODY_ENERGY_FIELDS, HEART_HEALTH_FIELDS, NAP_DETAIL_FIELDS, SLEEP_TEMPLATE_FIELDS, WORKOUT_DETAIL_FIELDS


def _style_section(
    worksheet,
    title_row,
    header_row,
    data_end_row,
    max_col,
    title
):
    """Apply consistent formatting to one BP/Sleep/HRV section."""

    title_fill = PatternFill(
        fill_type="solid",
        fgColor="D9EAF7"
    )

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="5B9BD5"
    )

    title_font = Font(
        color="000000",
        bold=True,
        size=13
    )

    header_font = Font(
        color="FFFFFF",
        bold=True,
        size=11
    )

    thin_side = Side(
        style="thin",
        color="B7B7B7"
    )

    border = Border(
        top=thin_side,
        bottom=thin_side,
        left=thin_side,
        right=thin_side
    )

    # Section title.
    if max_col > 1:
        worksheet.merge_cells(
            start_row=title_row,
            start_column=1,
            end_row=title_row,
            end_column=max_col
        )

    title_cell = worksheet.cell(
        row=title_row,
        column=1
    )

    title_cell.value = title
    title_cell.fill = title_fill
    title_cell.font = title_font
    title_cell.alignment = Alignment(
        horizontal="left",
        vertical="center"
    )

    worksheet.row_dimensions[
        title_row
    ].height = 24

    # Column headers.
    for cell in worksheet[
        header_row
    ][:max_col]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        cell.border = border

    worksheet.row_dimensions[
        header_row
    ].height = 52

    # Body cells.
    if data_end_row >= header_row + 1:
        for row in worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=data_end_row,
            min_col=1,
            max_col=max_col
        ):
            for cell in row:
                cell.border = border
                cell.alignment = Alignment(
                    vertical="center",
                    wrap_text=False
                )


def _write_dataframe_section(
    writer,
    sheet_name,
    startrow,
    section_title,
    dataframe
):
    """
    Write one dataframe into Original or Converted.

    startrow is zero-based, matching pandas.to_excel(startrow=...).
    Returns the zero-based row at which the next section can start.
    """

    # Row startrow is reserved for the section title.
    dataframe.to_excel(
        writer,
        sheet_name=sheet_name,
        index=False,
        startrow=startrow + 1
    )

    worksheet = writer.book[
        sheet_name
    ]

    title_row = startrow + 1
    header_row = startrow + 2
    max_col = max(
        len(dataframe.columns),
        1
    )

    data_end_row = (
        header_row
        + len(dataframe)
    )

    _style_section(
        worksheet,
        title_row,
        header_row,
        data_end_row,
        max_col,
        section_title
    )

    # One blank row between sections.
    return (
        startrow
        + len(dataframe)
        + 3
    )


def _write_activity_section(
    writer,
    sheet_name,
    startrow,
    dataframe,
    workout_summary_records=None,
    converted=False
):
    """
    Write Activity using the existing grouped-header layout and append
    Workouts horizontally after Heart Rate.

    Base columns:
        Date
        Activity
        Activity Data
        Activity Intensity
        Steps
        Heart Rate

    Workout columns:
        each workout occupies five columns:
            Time Range
            Workout Time
            Activity Burn
            Total Steps
            Avg HR

    At least three workout slots are always shown to match the supplied
    template. If any date has more than three workouts, extra five-column
    blocks are added automatically.
    """

    if workout_summary_records is None:
        workout_summary_records = []

    dataframe.to_excel(
        writer,
        sheet_name=sheet_name,
        index=False,
        startrow=startrow + 1
    )

    worksheet = writer.book[
        sheet_name
    ]

    group_row = (
        startrow + 1
    )

    header_row = (
        startrow + 2
    )

    data_end_row = (
        header_row
        + len(dataframe)
    )

    # --------------------------------------------------------
    # Workout records grouped by date.
    # --------------------------------------------------------

    workouts_by_date = {}

    for record in workout_summary_records:
        date_text = str(
            record.get(
                "date"
            )
            or ""
        )

        workouts_by_date.setdefault(
            date_text,
            []
        ).append(
            record
        )

    for records in workouts_by_date.values():
        records.sort(
            key=lambda item:
                item.get(
                    "workout_index"
                )
                or 9999
        )

    max_found_workouts = max(
        (
            len(records)
            for records in workouts_by_date.values()
        ),
        default=0
    )

    workout_slots = max(
        3,
        max_found_workouts
    )

    workout_start_col = 20

    max_col = (
        19
        + workout_slots * 5
    )

    # --------------------------------------------------------
    # Grouped top row - existing Activity groups.
    # --------------------------------------------------------

    worksheet.merge_cells(
        start_row=group_row,
        start_column=1,
        end_row=header_row,
        end_column=1
    )

    worksheet.cell(
        row=group_row,
        column=1
    ).value = "Date"

    groups = [
        (
            2,
            4,
            "Activity"
        ),
        (
            5,
            10,
            "Activity Data"
        ),
        (
            11,
            13,
            "Activity Intensity"
        ),
        (
            14,
            16,
            "Steps"
        ),
        (
            17,
            19,
            "Heart Rate"
        )
    ]

    for (
        start_col,
        end_col,
        title
    ) in groups:

        worksheet.merge_cells(
            start_row=group_row,
            start_column=start_col,
            end_row=group_row,
            end_column=end_col
        )

        worksheet.cell(
            row=group_row,
            column=start_col
        ).value = title

    # --------------------------------------------------------
    # Workout grouped headers.
    # --------------------------------------------------------

    if converted:
        workout_headers = [
            "Time Range",
            "Workout Time (minutes)",
            "Activity Burn (kcal)",
            "Total Steps (count)",
            "Avg HR (BPM)"
        ]
    else:
        workout_headers = [
            "Time Range",
            "Workout Time",
            "Activity Burn",
            "Total Steps",
            "Avg HR"
        ]

    for slot in range(
        workout_slots
    ):
        block_start = (
            workout_start_col
            + slot * 5
        )

        block_end = (
            block_start
            + 4
        )

        worksheet.merge_cells(
            start_row=group_row,
            start_column=block_start,
            end_row=group_row,
            end_column=block_end
        )

        worksheet.cell(
            row=group_row,
            column=block_start
        ).value = (
            "Workouts - Autodetected"
        )

        for offset, header in enumerate(
            workout_headers
        ):
            worksheet.cell(
                row=header_row,
                column=block_start + offset
            ).value = header

    # --------------------------------------------------------
    # Workout values - one Activity row per date, workouts expand right.
    # --------------------------------------------------------

    for row_offset, (_, activity_row) in enumerate(
        dataframe.iterrows(),
        start=header_row + 1
    ):
        date_text = str(
            activity_row.get(
                "Date",
                ""
            )
            or ""
        )

        day_workouts = workouts_by_date.get(
            date_text,
            []
        )

        for slot, workout in enumerate(
            day_workouts[:workout_slots]
        ):
            block_start = (
                workout_start_col
                + slot * 5
            )

            time_range = workout.get(
                "time_range"
            )

            workout_time = workout.get(
                "workout_time"
            )

            activity_burn = workout.get(
                "activity_burn"
            )

            total_steps = workout.get(
                "total_steps"
            )

            avg_hr = workout.get(
                "avg_hr"
            )

            if converted:
                workout_time = duration_to_minutes(
                    workout_time
                )

                activity_burn = parse_numeric_value(
                    activity_burn
                )

                total_steps = parse_numeric_value(
                    total_steps
                )

                avg_hr = parse_numeric_value(
                    avg_hr
                )

            values = [
                time_range,
                workout_time,
                activity_burn,
                total_steps,
                avg_hr
            ]

            for offset, value in enumerate(
                values
            ):
                worksheet.cell(
                    row=row_offset,
                    column=block_start + offset
                ).value = value

    # --------------------------------------------------------
    # Styling.
    # --------------------------------------------------------

    group_fill = PatternFill(
        fill_type="solid",
        fgColor="FFFFFF"
    )

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="5B9BD5"
    )

    group_font = Font(
        color="000000",
        bold=False,
        size=12
    )

    header_font = Font(
        color="FFFFFF",
        bold=True,
        size=11
    )

    group_side = Side(
        style="medium",
        color="000000"
    )

    thin_side = Side(
        style="thin",
        color="B7B7B7"
    )

    group_border = Border(
        top=group_side,
        bottom=group_side,
        left=group_side,
        right=group_side
    )

    body_border = Border(
        top=thin_side,
        bottom=thin_side,
        left=thin_side,
        right=thin_side
    )

    group_anchors = [
        1,
        2,
        5,
        11,
        14,
        17
    ] + [
        workout_start_col
        + slot * 5
        for slot in range(
            workout_slots
        )
    ]

    for column in group_anchors:
        cell = worksheet.cell(
            row=group_row,
            column=column
        )

        cell.fill = group_fill
        cell.font = group_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )
        cell.border = group_border

    # Blue second-level headers. Column A is merged with Date.
    for column in range(
        2,
        max_col + 1
    ):
        cell = worksheet.cell(
            row=header_row,
            column=column
        )

        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        cell.border = body_border

    worksheet.row_dimensions[
        group_row
    ].height = 24

    worksheet.row_dimensions[
        header_row
    ].height = 52

    # Body style.
    if data_end_row >= header_row + 1:
        for row in worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=data_end_row,
            min_col=1,
            max_col=max_col
        ):
            for cell in row:
                cell.border = body_border
                cell.alignment = Alignment(
                    vertical="center",
                    wrap_text=False
                )

    # One blank row after Activity + Workouts.
    return (
        startrow
        + len(dataframe)
        + 4
    )



def _write_heart_health_section(
    writer,
    sheet_name,
    startrow,
    dataframe,
    converted=False
):
    """
    Write Heart Health Predictions using the requested two-level layout:

        Date | Score number | Heart rate | Score | SDNN | Average HR
                              Avg/Max/Low   A/T/D   A/T/D   A/T/D

    Original preserves CIRCUL display units. Converted uses numeric
    values with units carried by the second-level column headers.
    """

    dataframe.to_excel(
        writer,
        sheet_name=sheet_name,
        index=False,
        startrow=startrow + 1
    )

    worksheet = writer.book[
        sheet_name
    ]

    group_row = startrow + 1
    header_row = startrow + 2
    data_end_row = header_row + len(
        dataframe
    )
    max_col = 14

    # Date and Score number are standalone fields spanning both header rows.
    worksheet.merge_cells(
        start_row=group_row,
        start_column=1,
        end_row=header_row,
        end_column=1
    )
    worksheet.cell(
        row=group_row,
        column=1
    ).value = "Date"

    worksheet.merge_cells(
        start_row=group_row,
        start_column=2,
        end_row=header_row,
        end_column=2
    )
    worksheet.cell(
        row=group_row,
        column=2
    ).value = "Score number"

    groups = [
        (3, 5, "Heart rate"),
        (6, 8, "Score"),
        (9, 11, "SDNN"),
        (12, 14, "Average HR")
    ]

    for start_col, end_col, title in groups:
        worksheet.merge_cells(
            start_row=group_row,
            start_column=start_col,
            end_row=group_row,
            end_column=end_col
        )
        worksheet.cell(
            row=group_row,
            column=start_col
        ).value = title

    if converted:
        headers = {
            3: "Average (BPM)",
            4: "Max (BPM)",
            5: "Lowest (BPM)",
            6: "Average",
            7: "Today",
            8: "Diff",
            9: "Average (ms)",
            10: "Today (ms)",
            11: "Diff (ms)",
            12: "Average (BPM)",
            13: "Today (BPM)",
            14: "Diff (BPM)"
        }
    else:
        headers = {
            3: "Average",
            4: "Max",
            5: "Lowest",
            6: "Average",
            7: "Today",
            8: "Diff",
            9: "Average",
            10: "Today",
            11: "Diff",
            12: "Average",
            13: "Today",
            14: "Diff"
        }

    for column, header in headers.items():
        worksheet.cell(
            row=header_row,
            column=column
        ).value = header

    group_fill = PatternFill(
        fill_type="solid",
        fgColor="FFFFFF"
    )
    header_fill = PatternFill(
        fill_type="solid",
        fgColor="5B9BD5"
    )
    group_font = Font(
        color="000000",
        bold=False,
        size=12
    )
    header_font = Font(
        color="FFFFFF",
        bold=True,
        size=11
    )
    group_side = Side(
        style="medium",
        color="000000"
    )
    thin_side = Side(
        style="thin",
        color="B7B7B7"
    )
    group_border = Border(
        top=group_side,
        bottom=group_side,
        left=group_side,
        right=group_side
    )
    body_border = Border(
        top=thin_side,
        bottom=thin_side,
        left=thin_side,
        right=thin_side
    )

    for column in [1, 2, 3, 6, 9, 12]:
        cell = worksheet.cell(
            row=group_row,
            column=column
        )
        cell.fill = group_fill
        cell.font = group_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )
        cell.border = group_border

    for column in range(3, max_col + 1):
        cell = worksheet.cell(
            row=header_row,
            column=column
        )
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True
        )
        cell.border = body_border

    worksheet.row_dimensions[group_row].height = 24
    worksheet.row_dimensions[header_row].height = 52

    if data_end_row >= header_row + 1:
        for row in worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=data_end_row,
            min_col=1,
            max_col=max_col
        ):
            for cell in row:
                cell.border = body_border
                cell.alignment = Alignment(
                    vertical="center",
                    wrap_text=False
                )

    return (
        startrow
        + len(dataframe)
        + 4
    )

def _autofit_two_tab_workbook(workbook):
    """Readable but bounded column widths for all output worksheets."""

    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A3"

        for (
            column_index,
            column_cells
        ) in enumerate(
            worksheet.columns,
            start=1
        ):
            max_length = 0

            for cell in column_cells:
                if cell.value is None:
                    continue

                max_length = max(
                    max_length,
                    len(str(cell.value))
                )

            column_letter = get_column_letter(
                column_index
            )

            worksheet.column_dimensions[
                column_letter
            ].width = min(
                max(max_length + 2, 10),
                28
            )



def _write_daily_flow_summary_sheet(
    writer,
    records
):
    """Write the independent Daily Flow short-summary worksheet."""

    records = copy.deepcopy(records or [])

    def _frame(filtered_records, columns, rename_map):
        dataframe = pd.DataFrame(
            filtered_records,
            columns=columns
        )

        if not dataframe.empty:
            sort_columns = [
                column
                for column in ["date", "time", "time_range"]
                if column in dataframe.columns
            ]

            if sort_columns:
                dataframe = dataframe.sort_values(
                    by=sort_columns
                )

        return dataframe.rename(
            columns=rename_map
        )

    bp_forecasts = [
        record
        for record in records
        if record.get("category") == "BP Forecasts"
    ]

    bp_calibrations = [
        record
        for record in records
        if record.get("category") == "BP Calibration"
    ]

    activity_records = [
        record
        for record in records
        if record.get("category") == "Physical Activity"
    ]

    sleep_records = [
        record
        for record in records
        if record.get("category") == "Sleep tracking / Sleep Apnea"
    ]

    nap_records = [
        record
        for record in records
        if record.get("category") == "Nap"
    ]

    bp_columns = [
        "date",
        "time",
        "sbp",
        "dbp",
    ]

    bp_rename = {
        "date": "Date",
        "time": "Time",
        "sbp": "SBP",
        "dbp": "DBP",
    }

    activity_columns = [
        "date",
        "time_range",
        "time_workout",
        "hr",
        "steps",
        "kcal",
    ]

    activity_rename = {
        "date": "Date",
        "time_range": "Time Range",
        "time_workout": "Time Workout",
        "hr": "HR",
        "steps": "Steps",
        "kcal": "Kcal",
    }

    sleep_columns = [
        "date",
        "time",
        "hr",
        "hrv",
        "recovery",
        "spo2",
        "odi",
    ]

    sleep_rename = {
        "date": "Date",
        "time": "Time",
        "hr": "HR",
        "hrv": "HRV",
        "recovery": "Recovery",
        "spo2": "SpO2",
        "odi": "ODI",
    }

    nap_columns = [
        "date",
        "time",
        "hr",
        "hrv",
        "recovery",
    ]

    nap_rename = {
        "date": "Date",
        "time": "Time",
        "hr": "HR",
        "hrv": "HRV",
        "recovery": "Recovery",
    }

    startrow = 0

    startrow = _write_dataframe_section(
        writer,
        "Daily Flow",
        startrow,
        "BP Forecasts",
        _frame(
            bp_forecasts,
            bp_columns,
            bp_rename
        )
    )

    startrow = _write_dataframe_section(
        writer,
        "Daily Flow",
        startrow,
        "BP Calibration",
        _frame(
            bp_calibrations,
            bp_columns,
            bp_rename
        )
    )

    # Keep Auto detected separate, then give every named workout type its own
    # section because CIRCUL can display arbitrary activity names.
    activity_titles = sorted(
        {
            record.get("title")
            for record in activity_records
            if record.get("title")
        },
        key=lambda value: (
            0 if value.strip().lower() == "auto detected" else 1,
            value.lower()
        )
    )

    # Always keep the Auto detected section visible even when a requested
    # date range contains no such activity card, matching the requested
    # Daily Flow template.
    if not any(
        title.strip().lower() == "auto detected"
        for title in activity_titles
    ):
        activity_titles.insert(0, "Auto detected")

    for title in activity_titles:
        title_records = [
            record
            for record in activity_records
            if record.get("title") == title
        ]

        section_title = (
            "Auto detected physical activity"
            if title.strip().lower() == "auto detected"
            else title
        )

        startrow = _write_dataframe_section(
            writer,
            "Daily Flow",
            startrow,
            section_title,
            _frame(
                title_records,
                activity_columns,
                activity_rename
            )
        )

    startrow = _write_dataframe_section(
        writer,
        "Daily Flow",
        startrow,
        "Sleep tracking / Sleep Apnea",
        _frame(
            sleep_records,
            sleep_columns,
            sleep_rename
        )
    )

    _write_dataframe_section(
        writer,
        "Daily Flow",
        startrow,
        "Nap",
        _frame(
            nap_records,
            nap_columns,
            nap_rename
        )
    )


def _write_my_metrics_sheet(
    writer,
    records
):
    """Write one current-day My Metrics snapshot row."""
    records = copy.deepcopy(records or [])

    fields = [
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

    dataframe = pd.DataFrame(
        records,
        columns=fields
    )

    dataframe = dataframe.rename(
        columns={
            "asleep_time": "Asleep Time",
            "heart_rate": "Heart rate",
            "activity_burn": "Activity burn",
            "skin_temperature": "Skin temperature",
            "steps": "Steps",
            "sleep_recovery": "Sleep recovery",
            "mental_stress": "Mental stress",
            "physical_stress": "Physical stress",
            "hrv_sdnn": "HRV (SDNN)",
            "hrv_rmssd": "HRV (RMSSD)",
            "sleep_debt": "Sleep debt",
        }
    )

    _write_dataframe_section(
        writer,
        "My Metrics",
        0,
        "My Metrics",
        dataframe
    )

def _write_insight_all_sheet(
    writer,
    records
):
    """Write Insight All as seven separate comparison-friendly table blocks.

    Extraction still returns one complete dictionary per date.  Only the Excel
    presentation is split into independent sections so the worksheet does not
    become one extremely wide row.
    """

    records = copy.deepcopy(records or [])

    if not records:
        # Keep a readable empty sheet with the requested section structure.
        records = []

    section_specs = [
        (
            "Sleep",
            [
                "date",
                "sleep_score",
                "sleep_sleep_duration",
                "sleep_still_needed",
                "sleep_suggestion_sleep_duration",
                "sleep_suggestion_bedtime",
                "sleep_bedtime",
                "sleep_wake_up",
                "sleep_awake_time",
                "sleep_rem_time",
                "sleep_light_time",
                "sleep_deep_time",
                "sleep_asleep_time",
                "sleep_efficiency",
                "sleep_body_movement",
                "sleep_hrv",
                "sleep_max_hr",
                "sleep_avg_hr",
                "sleep_avg_spo2",
                "sleep_recovery",
                *[f"sleep_nap_{index}" for index in range(1, 8)],
            ],
            {
                "date": "Date",
                "sleep_score": "Sleep Score",
                "sleep_sleep_duration": "Sleep: Sleep duration",
                "sleep_still_needed": "Sleep: Still needed",
                "sleep_suggestion_sleep_duration": "Today's suggestion: Sleep Duration",
                "sleep_suggestion_bedtime": "Today's suggestion: Bedtime",
                "sleep_bedtime": "Bedtime",
                "sleep_wake_up": "Wake up",
                "sleep_awake_time": "Awake time",
                "sleep_rem_time": "REM time",
                "sleep_light_time": "Light time",
                "sleep_deep_time": "Deep time",
                "sleep_asleep_time": "Asleep time",
                "sleep_efficiency": "Sleep efficiency",
                "sleep_body_movement": "Body movement",
                "sleep_hrv": "HRV",
                "sleep_max_hr": "Max HR",
                "sleep_avg_hr": "Avg HR",
                "sleep_avg_spo2": "Avg SpO2",
                "sleep_recovery": "Sleep recovery",
                **{f"sleep_nap_{index}": f"Nap {index}" for index in range(1, 8)},
            },
        ),
        (
            "Activity",
            [
                "date",
                "activity_score",
                "activity_steps_percent",
                "activity_time_percent",
                "activity_calories_percent",
                "activity_duration",
                "activity_steps",
                "activity_calories",
                "activity_time_progress",
                "activity_step_progress",
                "activity_cal_progress",
                "activity_resting_cal",
                *[f"activity_auto_detected_{index}" for index in range(1, 9)],
            ],
            {
                "date": "Date",
                "activity_score": "Activity Score",
                "activity_steps_percent": "Activity: Steps",
                "activity_time_percent": "Activity: Time",
                "activity_calories_percent": "Activity: Calories",
                "activity_duration": "Duration",
                "activity_steps": "Steps",
                "activity_calories": "Calories",
                "activity_time_progress": "Activity time progress",
                "activity_step_progress": "Activity step progress",
                "activity_cal_progress": "Activity cal progress",
                "activity_resting_cal": "Resting cal",
                **{
                    f"activity_auto_detected_{index}": f"Auto detected {index}"
                    for index in range(1, 9)
                },
            },
        ),
        (
            "Body Energy",
            [
                "date",
                "body_energy_score",
                "body_energy_restored_summary",
                "body_energy_expended_summary",
                "body_energy_maximum",
                "body_energy_minimum",
                "body_energy_restored",
                "body_energy_expended",
                "body_energy_max_mental_stress",
                "body_energy_mean_mental_stress",
                "body_energy_max_physical_stress",
                "body_energy_mean_physical_stress",
            ],
            {
                "date": "Date",
                "body_energy_score": "Body Energy - Score / Value",
                "body_energy_restored_summary": "Body Energy - Restored",
                "body_energy_expended_summary": "Body Energy - Expended",
                "body_energy_maximum": "Maximum",
                "body_energy_minimum": "Minimum",
                "body_energy_restored": "Restored",
                "body_energy_expended": "Expended",
                "body_energy_max_mental_stress": "Max mental stress",
                "body_energy_mean_mental_stress": "Mean mental stress",
                "body_energy_max_physical_stress": "Max physical stress",
                "body_energy_mean_physical_stress": "Mean physical stress",
            },
        ),
        (
            "HRV",
            [
                "date",
                "hrv_rmssd_change",
                "hrv_base",
                "hrv_sdnn",
                "hrv_sdann",
                "hrv_rmssd",
                "hrv_hfp",
                "hrv_lfp",
                "hrv_hf_lf",
                "hrv_summary_source",
                "hrv_detail_source",
            ],
            {
                "date": "Date",
                "hrv_rmssd_change": "HRV - RMSSD Change",
                "hrv_base": "HRV Base",
                "hrv_sdnn": "SDNN",
                "hrv_sdann": "SDANN",
                "hrv_rmssd": "RMSSD",
                "hrv_hfp": "HFP",
                "hrv_lfp": "LFP",
                "hrv_hf_lf": "HF/LF",
                "hrv_summary_source": "HRV Summary Source",
                "hrv_detail_source": "HRV Detail Source",
            },
        ),
        (
            "Sleep Apnea",
            [
                "date",
                "sleep_apnea_average",
                "sleep_apnea_classification",
                "sleep_apnea_summary_odi",
                "sleep_apnea_summary_events_count",
                "sleep_apnea_odi",
                "sleep_apnea_events_count",
                "sleep_apnea_max_duration",
                "sleep_apnea_mean_duration",
                "sleep_apnea_spo2",
                "sleep_apnea_le90_scale",
            ],
            {
                "date": "Date",
                "sleep_apnea_average": "Sleep Apnea: Average",
                "sleep_apnea_classification": "Sleep Apnea: Classification",
                "sleep_apnea_summary_odi": "Sleep Apnea: ODI",
                "sleep_apnea_summary_events_count": "Sleep Apnea: Events count",
                "sleep_apnea_odi": "ODI",
                "sleep_apnea_events_count": "Events count",
                "sleep_apnea_max_duration": "Max duration",
                "sleep_apnea_mean_duration": "Mean duration",
                "sleep_apnea_spo2": "SpO2",
                "sleep_apnea_le90_scale": "≤90 scale",
            },
        ),
        (
            "Heart Health Predictions",
            [
                "date",
                "heart_health_score",
                "heart_health_average",
                "heart_health_avg_hr_active_summary",
                "heart_health_max_hr_summary",
                "heart_health_rest_hr_summary",
                "heart_health_avg_hr",
                "heart_health_max_hr",
                "heart_health_rest_hr",
                "heart_health_avg_hr_active",
            ],
            {
                "date": "Date",
                "heart_health_score": "Heart Health Predictions: Score",
                "heart_health_average": "Heart Health Predictions: Average",
                "heart_health_avg_hr_active_summary": "Avg HR (active) - Summary",
                "heart_health_max_hr_summary": "Max HR - Summary",
                "heart_health_rest_hr_summary": "Rest HR - Summary",
                "heart_health_avg_hr": "Avg HR",
                "heart_health_max_hr": "Max HR",
                "heart_health_rest_hr": "Rest HR",
                "heart_health_avg_hr_active": "Avg HR (active)",
            },
        ),
        (
            "BP Forecasts",
            [
                "date",
                "bp_forecast_measurement_time",
                "bp_forecast_sbp",
                "bp_forecast_dbp",
                "bp_forecast_avg_dbp",
                "bp_forecast_min_dbp",
                "bp_forecast_avg_sbp",
                "bp_forecast_max_sbp",
            ],
            {
                "date": "Date",
                "bp_forecast_measurement_time": "BP Forecasts: Measurement time",
                "bp_forecast_sbp": "BP Forecasts: SBP",
                "bp_forecast_dbp": "BP Forecasts: DBP",
                "bp_forecast_avg_dbp": "Avg DBP",
                "bp_forecast_min_dbp": "Min DBP",
                "bp_forecast_avg_sbp": "Avg SBP",
                "bp_forecast_max_sbp": "Max SBP",
            },
        ),
    ]

    startrow = 0

    for section_title, fields, display_headers in section_specs:
        dataframe = pd.DataFrame(
            records,
            columns=fields,
        )

        if not dataframe.empty and "date" in dataframe.columns:
            dataframe = dataframe.sort_values(by=["date"])

        dataframe = dataframe.rename(columns=display_headers)

        startrow = _write_dataframe_section(
            writer,
            "insight_all",
            startrow,
            section_title,
            dataframe,
        )

    # Keep extraction audit information, but do not mix it into any data block.
    audit_dataframe = pd.DataFrame(
        records,
        columns=["date", "cards_found", "status"],
    )

    if not audit_dataframe.empty:
        audit_dataframe = audit_dataframe.sort_values(by=["date"])

    audit_dataframe = audit_dataframe.rename(
        columns={
            "date": "Date",
            "cards_found": "Cards found",
            "status": "Status",
        }
    )

    _write_dataframe_section(
        writer,
        "insight_all",
        startrow,
        "Insight All Audit",
        audit_dataframe,
    )




def _write_abnormal_values_sheet(
    writer,
    records
):
    """Create Abnormal Values only when at least one value is abnormal."""

    records = copy.deepcopy(records or [])

    if not records:
        return False

    dataframe = pd.DataFrame(
        records,
        columns=ABNORMAL_VALUE_FIELDS,
    )

    if not dataframe.empty:
        dataframe = dataframe.sort_values(
            by=["date", "measurement_time", "variable"],
            kind="stable",
        )

    dataframe = dataframe.rename(
        columns=ABNORMAL_VALUE_HEADERS
    )

    _write_dataframe_section(
        writer,
        "Abnormal Values",
        0,
        "Abnormal Values",
        dataframe,
    )

    worksheet = writer.book["Abnormal Values"]
    worksheet.freeze_panes = "A3"
    worksheet.sheet_properties.tabColor = "C00000"

    header_row = 2
    first_data_row = 3
    last_data_row = header_row + len(dataframe)

    abnormal_fill = PatternFill(
        fill_type="solid",
        fgColor="F4CCCC",
    )
    abnormal_font = Font(
        color="9C0006",
        bold=False,
    )

    if last_data_row >= first_data_row:
        for row in worksheet.iter_rows(
            min_row=first_data_row,
            max_row=last_data_row,
            min_col=1,
            max_col=worksheet.max_column,
        ):
            for cell in row:
                cell.fill = abnormal_fill
                cell.font = abnormal_font

    return True


def _write_data_verification_sheet(
    writer,
    records
):
    """Write comparison summary plus discrepancy-only detail rows.

    The verification engine keeps MATCH / NO_DATA / NOT_COMPARABLE internally so
    the batch can report coverage.  The visible detail table intentionally lists
    only actual problems, which keeps the worksheet useful during review.
    """

    records = copy.deepcopy(records or [])
    summary = verification_summary(records)

    summary_df = pd.DataFrame(
        [
            {"Metric": "Total configured checks", "Count": summary["total_checks"]},
            {"Metric": "Comparable checks", "Count": summary["comparable_checks"]},
            {"Metric": "Matched", "Count": summary["matched"]},
            {"Metric": "Discrepancies", "Count": summary["discrepancies"]},
            {"Metric": "No data on both sides", "Count": summary["no_data"]},
            {
                "Metric": "Not comparable / expected unavailable",
                "Count": summary["not_comparable"],
            },
        ]
    )

    startrow = _write_dataframe_section(
        writer,
        "Data Verification",
        0,
        "Data Verification Summary",
        summary_df,
    )

    issues = [
        record
        for record in records
        if record.get("status") in DISCREPANCY_STATUSES
    ]

    visible_fields = [
        "date",
        "section",
        "variable",
        "original_value",
        "insight_value",
        "difference",
        "unit",
        "status",
        "note",
    ]

    if issues:
        issues_df = pd.DataFrame(
            issues,
            columns=visible_fields,
        )

        issues_df = issues_df.sort_values(
            by=["date", "section", "variable"],
            kind="stable",
        )

        issues_df = issues_df.rename(
            columns={
                field: DATA_VERIFICATION_HEADERS[field]
                for field in visible_fields
            }
        )
    else:
        issues_df = pd.DataFrame(
            [
                {
                    "Date": "",
                    "Section": "",
                    "Variable": "No discrepancies detected.",
                    "Original Value": "",
                    "Insight Value": "",
                    "Difference (Insight - Original)": "",
                    "Unit": "",
                    "Status": "MATCH",
                    "Note": "All comparable extracted values matched.",
                }
            ]
        )

    detail_startrow = startrow

    _write_dataframe_section(
        writer,
        "Data Verification",
        detail_startrow,
        "Discrepancies",
        issues_df,
    )

    worksheet = writer.book["Data Verification"]

    # Locate the Status column in the discrepancy table and highlight problems.
    header_row = detail_startrow + 2
    first_data_row = header_row + 1
    last_data_row = header_row + len(issues_df)

    status_col = None

    for column in range(1, worksheet.max_column + 1):
        if worksheet.cell(row=header_row, column=column).value == "Status":
            status_col = column
            break

    if status_col is not None and last_data_row >= first_data_row:
        mismatch_fill = PatternFill(fill_type="solid", fgColor="F4CCCC")
        missing_fill = PatternFill(fill_type="solid", fgColor="FCE5CD")
        match_fill = PatternFill(fill_type="solid", fgColor="D9EAD3")

        for row in range(first_data_row, last_data_row + 1):
            status = str(
                worksheet.cell(row=row, column=status_col).value or ""
            ).strip()

            if status == "MISMATCH":
                fill = mismatch_fill
            elif status in {"ORIGINAL_ONLY", "INSIGHT_ONLY"}:
                fill = missing_fill
            elif status == "MATCH":
                fill = match_fill
            else:
                continue

            for column in range(1, worksheet.max_column + 1):
                worksheet.cell(row=row, column=column).fill = fill

    worksheet.freeze_panes = "A3"


def _write_verification_baseline_sheet(
    writer,
    records
):
    """Write the hidden baseline used for manual Insight-edit QA tests."""

    records = copy.deepcopy(records or [])

    fields = [
        "date",
        "section",
        "variable",
        "original_value",
        "original_field",
        "insight_field",
        "normalizer",
        "tolerance",
        "missing_policy",
        "unit",
        "note",
    ]

    headers = {
        "date": "Date",
        "section": "Section",
        "variable": "Variable",
        "original_value": "Original Value",
        "original_field": "Original Field",
        "insight_field": "Insight Field",
        "normalizer": "Normalizer",
        "tolerance": "Tolerance",
        "missing_policy": "Missing Policy",
        "unit": "Unit",
        "note": "Note",
    }

    dataframe = pd.DataFrame(records, columns=fields).rename(columns=headers)

    dataframe.to_excel(
        writer,
        sheet_name="Verification Baseline",
        index=False,
    )

    worksheet = writer.book["Verification Baseline"]
    worksheet.sheet_state = "hidden"


def export_to_excel(
    all_bp_records,
    all_sleep_records,
    all_hrv_records,
    all_activity_records,
    all_workout_summary_records,
    all_workout_detail_records,
    all_nap_detail_records,
    all_body_energy_records,
    all_heart_health_records,
    all_daily_flow_summary_records,
    all_my_metrics_records,
    daily_counts,
    all_insight_all_records=None,
    all_data_verification_records=None,
    all_abnormal_value_records=None
):
    """
    Priority 2 implementation.

    The extraction is run once. This function creates three worksheets:

        Original       - raw app values
        Converted      - analysis-ready numeric copy
        Workout Detail - one row per individual workout
        Nap Detail     - one row per individual nap
        Daily Flow     - short summary values shown directly on Daily Flow cards
        My Metrics     - current displayed-day values from Home -> My Metrics -> More
        insight_all    - independent raw all-Insight snapshot for comparison
        Data Verification - original-vs-Insight discrepancies
        Abnormal Values - conditional; created only when an abnormal value exists

    Workout summaries are appended horizontally to the Activity table in
    Original and Converted.
    """

    # ========================================================
    # 1. Build ORIGINAL datasets without conversion
    # ========================================================

    # ------------------------------
    # BP Original
    # ------------------------------

    bp_fields = [
        "date",
        "sbp",
        "sbp_measurement_time",
        "sbp_last_calibration_datetime",
        "dbp",
        "dbp_measurement_time",
        "dbp_last_calibration_datetime",
        "recent_calibration_before",
        "recent_calibration_after",
        "recent_calibration_datetime"
    ]

    bp_export_records = copy.deepcopy(
        all_bp_records
    )

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        counts = daily_counts.get(
            date_text,
            {
                "forecast": 0,
                "calibration": 0,
                "nap": 0,
                "sleep_tracking": 0,
                "sleep_apnea": 0,
                "sleep_detail": 0,
                "hrv": 0
            }
        )

        if counts["forecast"] == 0:
            empty_record = {
                field: ""
                for field in bp_fields
            }

            empty_record["date"] = date_text

            bp_export_records.append(
                empty_record
            )

    bp_original_df = pd.DataFrame(
        bp_export_records,
        columns=bp_fields
    )

    if not bp_original_df.empty:
        bp_original_df = bp_original_df.sort_values(
            by=[
                "date",
                "sbp_measurement_time"
            ]
        )

    bp_original_df = bp_original_df.rename(
        columns={
            "date":
                "Date",

            "sbp":
                "SBP mmHg",

            "sbp_measurement_time":
                "Measurement Time",

            "sbp_last_calibration_datetime":
                "Last calibration Date time",

            "dbp":
                "DBP mmHg",

            "dbp_measurement_time":
                "Measurement Time",

            "dbp_last_calibration_datetime":
                "Last calibration Date time",

            "recent_calibration_before":
                "Before",

            "recent_calibration_after":
                "After",

            "recent_calibration_datetime":
                "Date Time"
        }
    )

    # ------------------------------
    # Sleep Original
    # ------------------------------

    sleep_original_records = (
        build_daily_sleep_export_records(
            all_sleep_records
        )
    )

    sleep_original_df = pd.DataFrame(
        sleep_original_records,
        columns=SLEEP_TEMPLATE_FIELDS
    )

    if not sleep_original_df.empty:
        sleep_original_df = (
            sleep_original_df.sort_values(
                by=["date"]
            )
        )

    sleep_original_rename = {
        "date":
            "Date",

        "sdnn":
            "SDNN",

        "odi":
            "ODI",

        "summary_avg_hr":
            "Avg HR",

        "avg_spo2":
            "Avg SpO2",

        "sleep_duration_time":
            "Sleep Duration Time",

        "still_needed_time":
            "Still Needed Time",

        "sleep_apnea_time_range":
            "Sleep Apnea Time Range",

        "nap_time_range":
            "Nap Time Range",

        "time_asleep":
            "Time asleep",

        "awake_duration":
            "Awake Time",

        "rem_duration":
            "REM Time",

        "light_duration":
            "Light Time",

        "deep_duration":
            "Deep Time",

        "awake_percent":
            "Awake Percent",

        "rem_percent":
            "REM Percent",

        "light_percent":
            "Light Percent",

        "deep_percent":
            "Deep Percent",

        "spo2_lt95_time":
            "<95% Time",

        "spo2_lt90_time":
            "<90% Time",

        "spo2_lt85_time":
            "<85% Time",

        "spo2_lt80_time":
            "<80% Time",

        "spo2_lt70_time":
            "<70% Time",

        "spo2_lt60_time":
            "<60% Time",

        "spo2_lt95_percent":
            "<95% Percent",

        "spo2_lt90_percent":
            "<90% Percent",

        "spo2_lt85_percent":
            "<85% Percent",

        "spo2_lt80_percent":
            "<80% Percent",

        "spo2_lt70_percent":
            "<70% Percent",

        "spo2_lt60_percent":
            "<60% Percent",

        "spo2_below_90_total_duration":
            (
                "Total duration of blood oxygen "
                "less than 90%"
            ),

        "odi_lt95_frequency":
            "SpO2 <95% Frequency",

        "odi_lt90_frequency":
            "SpO2 <90% Frequency",

        "odi_lt85_frequency":
            "SpO2 <85% Frequency",

        "odi_lt80_frequency":
            "SpO2 <80% Frequency",

        "odi_lt70_frequency":
            "SpO2 <70% Frequency",

        "odi_lt60_frequency":
            "SpO2 <60% Frequency",

        "odi_lt95_percent":
            "SpO2 <95% Percent",

        "odi_lt90_percent":
            "SpO2 <90% Percent",

        "odi_lt85_percent":
            "SpO2 <85% Percent",

        "odi_lt80_percent":
            "SpO2 <80% Percent",

        "odi_lt70_percent":
            "SpO2 <70% Percent",

        "odi_lt60_percent":
            "SpO2 <60% Percent",

        "apnea_counts":
            "Apnea counts (times)",

        "hr_avg":
            "HR Average",

        "hr_max":
            "HR Max",

        "hr_lowest":
            "HR Lowest",

        "resp_avg":
            "RR Average",

        "resp_max":
            "RR Max",

        "resp_lowest":
            "RR Lowest",

        "skin_temp_avg":
            "SS Average",

        "skin_temp_max":
            "SS Max",

        "skin_temp_lowest":
            "SS Lowest"
    }

    sleep_original_df = (
        sleep_original_df.rename(
            columns=sleep_original_rename
        )
    )

    # ------------------------------
    # HRV Original
    # ------------------------------

    hrv_fields = [
        "date",
        "analyze_heartbeat_count",
        "average_heart_rate",
        "maximum_rr_interval",
        "slowest_heart_rate",
        "fastest_heart_rate",
        "sdnn",
        "sdann",
        "rmssd",
        "nn50",
        "pnn50",
        "triangle_idx",
        "hfp",
        "lfp",
        "lf_hf"
    ]

    hrv_original_df = pd.DataFrame(
        copy.deepcopy(
            all_hrv_records
        ),
        columns=hrv_fields
    )

    if not hrv_original_df.empty:
        hrv_original_df = (
            hrv_original_df.sort_values(
                by=["date"]
            )
        )

    hrv_original_rename = {
        "date":
            "Date",

        "analyze_heartbeat_count":
            "Average heart beat count",

        "average_heart_rate":
            "Average heart rate",

        "maximum_rr_interval":
            "Maximum RR interval",

        "slowest_heart_rate":
            "Slowest heart rate",

        "fastest_heart_rate":
            "Fastest heart rate",

        "sdnn":
            "SDNN",

        "sdann":
            "SDANN",

        "rmssd":
            "RMSSD",

        "nn50":
            "NN50",

        "pnn50":
            "PNN50",

        "triangle_idx":
            "TriangleIdx",

        "hfp":
            "HFP",

        "lfp":
            "LFP",

        "lf_hf":
            "LF/HF"
    }

    hrv_original_df = (
        hrv_original_df.rename(
            columns=hrv_original_rename
        )
    )

    # ------------------------------
    # Activity Original
    # ------------------------------

    activity_export_records = copy.deepcopy(
        all_activity_records
    )

    existing_activity_dates = {
        record.get(
            "date"
        )
        for record in activity_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if date_text not in existing_activity_dates:
            activity_export_records.append(
                empty_activity_record(
                    target_date,
                    status="No Data"
                )
            )

    activity_original_df = pd.DataFrame(
        activity_export_records,
        columns=ACTIVITY_TEMPLATE_FIELDS
    )

    if not activity_original_df.empty:
        activity_original_df = (
            activity_original_df.sort_values(
                by=["date"]
            )
        )

    activity_original_df = (
        activity_original_df.rename(
            columns={
                "date":
                    "Date",

                # Activity
                "activity_burn":
                    "Activity burn",

                "total_steps":
                    "Total Steps",

                "activity_time":
                    "Activity time",

                # Activity Data
                "activity_data_total_steps":
                    "Total Steps",

                "activity_data_activity_burn":
                    "Activity burn",

                "walking_distance":
                    "walking distance",

                "total_burn":
                    "total burn",

                "activity_data_activity_time":
                    "activity time",

                "average_heart_rate":
                    "average heart rate",

                # Activity Intensity
                "intensity_high":
                    "Intensity high",

                "intensity_low":
                    "Intensity low",

                "intensity_activity_time":
                    "activity time",

                # Steps
                "steps_max":
                    "max",

                "steps_lowest":
                    "lowest",

                "steps":
                    "steps",

                # Heart Rate
                "heart_rate_average":
                    "average",

                "heart_rate_max":
                    "max",

                "heart_rate_lowest":
                    "lowest"
            }
        )
    )


    # ------------------------------
    # Body Energy Original
    # ------------------------------

    body_energy_export_records = (
        copy.deepcopy(
            all_body_energy_records
        )
    )

    existing_body_energy_dates = {
        record.get(
            "date"
        )
        for record in body_energy_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if (
            date_text
            not in existing_body_energy_dates
        ):
            body_energy_export_records.append(
                empty_body_energy_record(
                    target_date,
                    status="No Data"
                )
            )

    body_energy_original_df = pd.DataFrame(
        body_energy_export_records,
        columns=BODY_ENERGY_FIELDS
    )

    if not body_energy_original_df.empty:
        body_energy_original_df = (
            body_energy_original_df.sort_values(
                by=["date"]
            )
        )

    body_energy_original_df = (
        body_energy_original_df.rename(
            columns={
                "date":
                    "Date",

                "body_energy":
                    "Body Energy",

                "maximum":
                    "Maximum",

                "minimum":
                    "Minimum",

                "restored":
                    "Restored",

                "expended":
                    "Expended",

                "max_mental_stress":
                    "Max mental stress",

                "mean_mental_stress":
                    "Mean mental stress",

                "max_physical_stress":
                    "Max physical stress",

                "mean_physical_stress":
                    "Mean physical stress"
            }
        )
    )

    # ------------------------------
    # Heart Health Predictions Original
    # ------------------------------

    heart_health_export_records = (
        copy.deepcopy(
            all_heart_health_records
        )
    )

    existing_heart_health_dates = {
        record.get(
            "date"
        )
        for record in heart_health_export_records
    }

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = target_date.isoformat()

        if (
            date_text
            not in existing_heart_health_dates
        ):
            heart_health_export_records.append(
                empty_heart_health_record(
                    target_date,
                    status="No Data"
                )
            )

    heart_health_original_df = pd.DataFrame(
        heart_health_export_records,
        columns=HEART_HEALTH_FIELDS
    )

    if not heart_health_original_df.empty:
        heart_health_original_df = (
            heart_health_original_df.sort_values(
                by=["date"]
            )
        )

    heart_health_original_df = (
        heart_health_original_df.rename(
            columns={
                "date": "Date",
                "score_number": "Score number",
                "heart_rate_average": "Average",
                "heart_rate_max": "Max",
                "heart_rate_lowest": "Lowest",
                "score_average": "Average",
                "score_today": "Today",
                "score_diff": "Diff",
                "sdnn_average": "Average",
                "sdnn_today": "Today",
                "sdnn_diff": "Diff",
                "average_hr_average": "Average",
                "average_hr_today": "Today",
                "average_hr_diff": "Diff"
            }
        )
    )

    # ========================================================
    # 2. Build CONVERTED datasets from separate copies
    # ========================================================

    # ------------------------------
    # BP Converted
    # ------------------------------

    bp_converted_records = (
        build_converted_bp_records(
            bp_export_records
        )
    )

    bp_converted_fields = [
        "date",
        "sbp",
        "sbp_measurement_time",
        "sbp_last_calibration_datetime",
        "dbp",
        "dbp_measurement_time",
        "dbp_last_calibration_datetime",
        "before_sbp",
        "before_dbp",
        "after_sbp",
        "after_dbp",
        "recent_calibration_datetime"
    ]

    bp_converted_df = pd.DataFrame(
        bp_converted_records,
        columns=bp_converted_fields
    )

    if not bp_converted_df.empty:
        bp_converted_df = (
            bp_converted_df.sort_values(
                by=[
                    "date",
                    "sbp_measurement_time"
                ]
            )
        )

    bp_converted_df = bp_converted_df.rename(
        columns={
            "date":
                "Date",

            "sbp":
                "SBP (mmHg)",

            "sbp_measurement_time":
                "Measurement Time",

            "sbp_last_calibration_datetime":
                "Last calibration Date time",

            "dbp":
                "DBP (mmHg)",

            "dbp_measurement_time":
                "Measurement Time",

            "dbp_last_calibration_datetime":
                "Last calibration Date time",

            "before_sbp":
                "Before SBP (mmHg)",

            "before_dbp":
                "Before DBP (mmHg)",

            "after_sbp":
                "After SBP (mmHg)",

            "after_dbp":
                "After DBP (mmHg)",

            "recent_calibration_datetime":
                "Date Time"
        }
    )

    # ------------------------------
    # Sleep Converted
    # ------------------------------

    sleep_converted_records = (
        convert_sleep_rows_for_analysis(
            sleep_original_records
        )
    )

    sleep_converted_df = pd.DataFrame(
        sleep_converted_records,
        columns=SLEEP_TEMPLATE_FIELDS
    )

    if not sleep_converted_df.empty:
        sleep_converted_df = (
            sleep_converted_df.sort_values(
                by=["date"]
            )
        )

    sleep_converted_rename = {
        "date":
            "Date",

        "sdnn":
            "SDNN (ms)",

        "odi":
            "ODI (events/hour)",

        "summary_avg_hr":
            "Avg HR (BPM)",

        "avg_spo2":
            "Avg SpO2 (%)",

        "sleep_duration_time":
            "Sleep Duration Time (minutes)",

        "still_needed_time":
            "Still Needed Time (minutes)",

        "sleep_apnea_time_range":
            "Sleep Apnea Time Range",

        "nap_time_range":
            "Nap Time Range",

        "time_asleep":
            "Time asleep (minutes)",

        "awake_duration":
            "Awake Time (minutes)",

        "rem_duration":
            "REM Time (minutes)",

        "light_duration":
            "Light Time (minutes)",

        "deep_duration":
            "Deep Time (minutes)",

        "awake_percent":
            "Awake Percent (%)",

        "rem_percent":
            "REM Percent (%)",

        "light_percent":
            "Light Percent (%)",

        "deep_percent":
            "Deep Percent (%)",

        "spo2_lt95_time":
            "<95% Time (minutes)",

        "spo2_lt90_time":
            "<90% Time (minutes)",

        "spo2_lt85_time":
            "<85% Time (minutes)",

        "spo2_lt80_time":
            "<80% Time (minutes)",

        "spo2_lt70_time":
            "<70% Time (minutes)",

        "spo2_lt60_time":
            "<60% Time (minutes)",

        "spo2_lt95_percent":
            "<95% Percent (%)",

        "spo2_lt90_percent":
            "<90% Percent (%)",

        "spo2_lt85_percent":
            "<85% Percent (%)",

        "spo2_lt80_percent":
            "<80% Percent (%)",

        "spo2_lt70_percent":
            "<70% Percent (%)",

        "spo2_lt60_percent":
            "<60% Percent (%)",

        "spo2_below_90_total_duration":
            (
                "Total duration of blood oxygen "
                "less than 90% (minutes)"
            ),

        "odi_lt95_frequency":
            "SpO2 <95% Frequency (times)",

        "odi_lt90_frequency":
            "SpO2 <90% Frequency (times)",

        "odi_lt85_frequency":
            "SpO2 <85% Frequency (times)",

        "odi_lt80_frequency":
            "SpO2 <80% Frequency (times)",

        "odi_lt70_frequency":
            "SpO2 <70% Frequency (times)",

        "odi_lt60_frequency":
            "SpO2 <60% Frequency (times)",

        "odi_lt95_percent":
            "SpO2 <95% Percent (%)",

        "odi_lt90_percent":
            "SpO2 <90% Percent (%)",

        "odi_lt85_percent":
            "SpO2 <85% Percent (%)",

        "odi_lt80_percent":
            "SpO2 <80% Percent (%)",

        "odi_lt70_percent":
            "SpO2 <70% Percent (%)",

        "odi_lt60_percent":
            "SpO2 <60% Percent (%)",

        "apnea_counts":
            "Apnea counts (times)",

        "hr_avg":
            "HR Average (BPM)",

        "hr_max":
            "HR Max (BPM)",

        "hr_lowest":
            "HR Lowest (BPM)",

        "resp_avg":
            "RR Average (brpm)",

        "resp_max":
            "RR Max (brpm)",

        "resp_lowest":
            "RR Lowest (brpm)",

        "skin_temp_avg":
            "SS Average (°F)",

        "skin_temp_max":
            "SS Max (°F)",

        "skin_temp_lowest":
            "SS Lowest (°F)"
    }

    sleep_converted_df = (
        sleep_converted_df.rename(
            columns=sleep_converted_rename
        )
    )

    # ------------------------------
    # HRV Converted
    # ------------------------------

    hrv_converted_records = (
        build_converted_hrv_records(
            all_hrv_records
        )
    )

    hrv_converted_df = pd.DataFrame(
        hrv_converted_records,
        columns=hrv_fields
    )

    if not hrv_converted_df.empty:
        hrv_converted_df = (
            hrv_converted_df.sort_values(
                by=["date"]
            )
        )

    hrv_converted_df = hrv_converted_df.rename(
        columns={
            "date":
                "Date",

            "analyze_heartbeat_count":
                "Average heart beat count",

            "average_heart_rate":
                "Average heart rate (BPM)",

            "maximum_rr_interval":
                "Maximum RR interval (ms)",

            "slowest_heart_rate":
                "Slowest heart rate (BPM)",

            "fastest_heart_rate":
                "Fastest heart rate (BPM)",

            "sdnn":
                "SDNN (ms)",

            "sdann":
                "SDANN (ms)",

            "rmssd":
                "RMSSD (ms)",

            "nn50":
                "NN50 (count)",

            "pnn50":
                "PNN50 (%)",

            "triangle_idx":
                "TriangleIdx",

            "hfp":
                "HFP (ms²)",

            "lfp":
                "LFP (ms²)",

            "lf_hf":
                "LF/HF ratio"
        }
    )

    # ------------------------------
    # Activity Converted
    # ------------------------------

    activity_converted_records = (
        build_converted_activity_records(
            activity_export_records
        )
    )

    activity_converted_df = pd.DataFrame(
        activity_converted_records,
        columns=ACTIVITY_TEMPLATE_FIELDS
    )

    if not activity_converted_df.empty:
        activity_converted_df = (
            activity_converted_df.sort_values(
                by=["date"]
            )
        )

    activity_converted_df = (
        activity_converted_df.rename(
            columns={
                "date":
                    "Date",

                # Activity
                "activity_burn":
                    "Activity burn (kcal)",

                "total_steps":
                    "Total Steps (count)",

                "activity_time":
                    "Activity time (minutes)",

                # Activity Data
                "activity_data_total_steps":
                    "Total Steps (count)",

                "activity_data_activity_burn":
                    "Activity burn (kcal)",

                "walking_distance":
                    "walking distance (miles)",

                "total_burn":
                    "total burn (kcal)",

                "activity_data_activity_time":
                    "activity time (minutes)",

                "average_heart_rate":
                    "average heart rate (BPM)",

                # Activity Intensity
                "intensity_high":
                    "Intensity high (minutes)",

                "intensity_low":
                    "Intensity low (minutes)",

                "intensity_activity_time":
                    "activity time (minutes)",

                # Steps
                "steps_max":
                    "max (steps)",

                "steps_lowest":
                    "lowest (steps)",

                "steps":
                    "steps (count)",

                # Heart Rate
                "heart_rate_average":
                    "average (BPM)",

                "heart_rate_max":
                    "max (BPM)",

                "heart_rate_lowest":
                    "lowest (BPM)"
            }
        )
    )


    # ------------------------------
    # Body Energy Converted
    # ------------------------------

    body_energy_converted_records = (
        build_converted_body_energy_records(
            body_energy_export_records
        )
    )

    body_energy_converted_df = pd.DataFrame(
        body_energy_converted_records,
        columns=BODY_ENERGY_FIELDS
    )

    if not body_energy_converted_df.empty:
        body_energy_converted_df = (
            body_energy_converted_df.sort_values(
                by=["date"]
            )
        )

    body_energy_converted_df = (
        body_energy_converted_df.rename(
            columns={
                "date":
                    "Date",

                "body_energy":
                    "Body Energy",

                "maximum":
                    "Maximum",

                "minimum":
                    "Minimum",

                "restored":
                    "Restored",

                "expended":
                    "Expended",

                "max_mental_stress":
                    "Max mental stress",

                "mean_mental_stress":
                    "Mean mental stress",

                "max_physical_stress":
                    "Max physical stress",

                "mean_physical_stress":
                    "Mean physical stress"
            }
        )
    )

    # ------------------------------
    # Heart Health Predictions Converted
    # ------------------------------

    heart_health_converted_records = (
        build_converted_heart_health_records(
            heart_health_export_records
        )
    )

    heart_health_converted_df = pd.DataFrame(
        heart_health_converted_records,
        columns=HEART_HEALTH_FIELDS
    )

    if not heart_health_converted_df.empty:
        heart_health_converted_df = (
            heart_health_converted_df.sort_values(
                by=["date"]
            )
        )

    heart_health_converted_df = (
        heart_health_converted_df.rename(
            columns={
                "date": "Date",
                "score_number": "Score number",
                "heart_rate_average": "Average (BPM)",
                "heart_rate_max": "Max (BPM)",
                "heart_rate_lowest": "Lowest (BPM)",
                "score_average": "Average",
                "score_today": "Today",
                "score_diff": "Diff",
                "sdnn_average": "Average (ms)",
                "sdnn_today": "Today (ms)",
                "sdnn_diff": "Diff (ms)",
                "average_hr_average": "Average (BPM)",
                "average_hr_today": "Today (BPM)",
                "average_hr_diff": "Diff (BPM)"
            }
        )
    )

    # ========================================================
    # Workout Detail worksheet - one row per workout
    # ========================================================

    workout_detail_export_records = copy.deepcopy(
        all_workout_detail_records
    )

    workout_detail_export_records.sort(
        key=lambda record: (
            record.get(
                "date"
            )
            or "",

            record.get(
                "workout_index"
            )
            or 9999
        )
    )

    workout_detail_df = pd.DataFrame(
        workout_detail_export_records,
        columns=WORKOUT_DETAIL_FIELDS
    )

    workout_detail_df = (
        workout_detail_df.rename(
            columns={
                "date_time":
                    "Date/time",

                "total_workout_time":
                    "Total Workout Time",

                "average_hr":
                    "Average HR",

                "activity_burn":
                    "Activity Burn",

                "max_hr":
                    "Max Hr",

                "steps":
                    "Steps",

                "cadence":
                    "Cadence",

                "hr_avg":
                    "HR Avg",

                "hr_max":
                    "HR Max",

                "hr_lowest":
                    "HR Lowest",

                "steps_max":
                    "Steps Max",

                "steps_lowest":
                    "Steps Lowest",

                "steps_total":
                    "Steps Total",

                "intensity_high":
                    "Intensity High",

                "intensity_low":
                    "Intensity Low",

                "intensity_activity":
                    "Intensity Activity"
            }
        )
    )

    # ========================================================
    # Nap Detail worksheet - one row per nap
    # ========================================================

    nap_detail_export_records = copy.deepcopy(
        all_nap_detail_records
    )

    nap_detail_export_records.sort(
        key=lambda record: (
            record.get("date") or "",
            record.get("nap_time_range") or ""
        )
    )

    nap_detail_df = pd.DataFrame(
        nap_detail_export_records,
        columns=NAP_DETAIL_FIELDS
    )

    nap_detail_df = nap_detail_df.rename(
        columns={
            "date": "Date",
            "nap_time_range": "Nap: Time range",
            "time_asleep": "Sleep Stages: Time Asleep",
            "sleep_period": "Sleep Stages: Sleep period is",
            "tracking_time": "Sleep Stages: tracking time is",
            "awake_duration": "Sleep Stages: Awake",
            "rem_duration": "Sleep Stages: REM",
            "light_duration": "Sleep Stages: Light",
            "deep_duration": "Sleep Stages: Deep",
            "hr_avg": "HR: Avg",
            "hr_max": "HR: Max",
            "hr_lowest": "HR: Lowest",
            "resp_avg": "RR: Avg",
            "resp_max": "RR: Max",
            "resp_lowest": "RR: Lowest",
            "skin_temp_avg": "SS: Avg",
            "skin_temp_max": "SS: Max",
            "skin_temp_lowest": "SS: Lowest"
        }
    )

    # ========================================================
    # 3. Write FOUR worksheets
    # ========================================================

    with pd.ExcelWriter(
        OUTPUT_FILE,
        engine="openpyxl"
    ) as writer:
        original_startrow = 0

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "BP",
                bp_original_df
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "Sleep",
                sleep_original_df
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "HRV",
                hrv_original_df
            )
        )

        original_startrow = (
            _write_activity_section(
                writer,
                "Original",
                original_startrow,
                activity_original_df,
                all_workout_summary_records,
                converted=False
            )
        )

        original_startrow = (
            _write_dataframe_section(
                writer,
                "Original",
                original_startrow,
                "Body Energy",
                body_energy_original_df
            )
        )

        original_startrow = (
            _write_heart_health_section(
                writer,
                "Original",
                original_startrow,
                heart_health_original_df,
                converted=False
            )
        )

        converted_startrow = 0

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "BP",
                bp_converted_df
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "Sleep",
                sleep_converted_df
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "HRV",
                hrv_converted_df
            )
        )

        converted_startrow = (
            _write_activity_section(
                writer,
                "Converted",
                converted_startrow,
                activity_converted_df,
                all_workout_summary_records,
                converted=True
            )
        )

        converted_startrow = (
            _write_dataframe_section(
                writer,
                "Converted",
                converted_startrow,
                "Body Energy",
                body_energy_converted_df
            )
        )

        converted_startrow = (
            _write_heart_health_section(
                writer,
                "Converted",
                converted_startrow,
                heart_health_converted_df,
                converted=True
            )
        )

        _write_dataframe_section(
            writer,
            "Workout Detail",
            0,
            "Workout Detail",
            workout_detail_df
        )

        _write_dataframe_section(
            writer,
            "Nap Detail",
            0,
            "Nap Detail",
            nap_detail_df
        )

        _write_daily_flow_summary_sheet(
            writer,
            all_daily_flow_summary_records
        )

        _write_my_metrics_sheet(
            writer,
            all_my_metrics_records
        )

        _write_insight_all_sheet(
            writer,
            all_insight_all_records
        )

        _write_data_verification_sheet(
            writer,
            all_data_verification_records
        )

        _write_verification_baseline_sheet(
            writer,
            all_data_verification_records
        )

        _write_abnormal_values_sheet(
            writer,
            all_abnormal_value_records
        )

        _autofit_two_tab_workbook(
            writer.book
        )

    print("\n" + "=" * 70)
    print(
        "Excel exported successfully."
    )
    print(
        f"File: {OUTPUT_FILE}"
    )
    worksheet_names = [
        "Original",
        "Converted",
        "Workout Detail",
        "Nap Detail",
        "Daily Flow",
        "My Metrics",
        "insight_all",
        "Data Verification",
    ]

    if all_abnormal_value_records:
        worksheet_names.append("Abnormal Values")

    print(
        "Worksheets: " + ", ".join(worksheet_names)
    )
    print("=" * 70)
