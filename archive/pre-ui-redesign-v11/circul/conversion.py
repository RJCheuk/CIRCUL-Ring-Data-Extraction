"""Original-to-Converted analysis transformations.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import re
import copy

from .calendar_utils import date_range
from .config import END_DATE, START_DATE
from .schemas import BODY_ENERGY_FIELDS, HEART_HEALTH_FIELDS, SLEEP_TEMPLATE_FIELDS
from .ui_helpers import combine_unique_text_values, has_value


def parse_numeric_value(value):
    """
    Return a numeric int/float from a value that may contain a unit.

    Examples:
        77.3ms  -> 77.3
        59bpm   -> 59
        94%     -> 94
        96.7°F  -> 96.7
        153times -> 153

    This helper is used ONLY on fields that are known to be measurements.
    It is never applied to dates, clock times, or time ranges.
    """

    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return int(value)

    if isinstance(value, (int, float)):
        return value

    text = str(value).strip().replace(",", "")

    match = re.search(
        r"[-+]?\d+(?:\.\d+)?",
        text
    )

    if not match:
        return None

    number_text = match.group(0)

    try:
        number = float(number_text)
    except ValueError:
        return None

    if number.is_integer():
        return int(number)

    return number


def duration_to_minutes(value):
    """
    Convert a duration to numeric total minutes.

    Supported examples:
        7h22min       -> 442
        7 hr 22 min   -> 442
        15min         -> 15
        32min39s      -> 32.65
        1h42min12s    -> 102.2

    The returned value is NUMERIC ONLY: no "min" suffix.

    This function is called only for known duration fields, so clock
    times and ranges such as 21:54-08:59 are never passed into it.
    """

    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return int(value)

    if isinstance(value, (int, float)):
        # If the value is already numeric, treat it as minutes.
        return value

    text = str(value).strip().lower()

    # A plain numeric string is already minutes.
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text):
        return parse_numeric_value(text)

    hour_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|h)",
        text
    )

    minute_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|min|m)(?!s)",
        text
    )

    second_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|sec|s)",
        text
    )

    if not any((hour_match, minute_match, second_match)):
        return None

    hours = (
        float(hour_match.group(1))
        if hour_match
        else 0.0
    )

    minutes = (
        float(minute_match.group(1))
        if minute_match
        else 0.0
    )

    seconds = (
        float(second_match.group(1))
        if second_match
        else 0.0
    )

    total_minutes = (
        hours * 60.0
        + minutes
        + seconds / 60.0
    )

    total_minutes = round(
        total_minutes,
        2
    )

    if float(total_minutes).is_integer():
        return int(total_minutes)

    return total_minutes


def parse_bp_pair(value):
    """
    Convert a BP pair such as "95/57" into two numeric values.

    Returns:
        (95, 57)

    If a pair cannot be parsed, returns:
        (None, None)
    """

    if value is None or value == "":
        return None, None

    text = str(value).strip()

    match = re.search(
        r"([-+]?\d+(?:\.\d+)?)"
        r"\s*/\s*"
        r"([-+]?\d+(?:\.\d+)?)",
        text
    )

    if not match:
        return None, None

    return (
        parse_numeric_value(match.group(1)),
        parse_numeric_value(match.group(2))
    )


def convert_sleep_rows_for_analysis(rows):
    """
    Return a converted deep copy of daily Sleep rows.

    - Durations become numeric total minutes.
    - Measurement values become numeric only.
    - Date and clock-time ranges remain unchanged.
    - The input rows are never modified.
    """

    converted = copy.deepcopy(rows)

    duration_fields = {
        "sleep_duration_time",
        "still_needed_time",
        "time_asleep",
        "awake_duration",
        "rem_duration",
        "light_duration",
        "deep_duration",
        "spo2_lt95_time",
        "spo2_lt90_time",
        "spo2_lt85_time",
        "spo2_lt80_time",
        "spo2_lt70_time",
        "spo2_lt60_time",
        "spo2_below_90_total_duration"
    }

    text_fields = {
        "date",
        "sleep_apnea_time_range",
        "nap_time_range"
    }

    for row in converted:
        for field in SLEEP_TEMPLATE_FIELDS:
            value = row.get(field)

            if field in text_fields:
                # Preserve dates / exact clock-time ranges.
                continue

            if field in duration_fields:
                row[field] = duration_to_minutes(
                    value
                )

            else:
                row[field] = parse_numeric_value(
                    value
                )

    return converted


def build_converted_bp_records(bp_export_records):
    """
    Build the analysis-ready BP dataset without modifying Original.

    SBP/DBP become numeric values with units in headers.
    Recent Calibration pairs are split into numeric SBP/DBP columns so
    the Converted sheet does not contain values such as "95/57".
    """

    converted = []

    for record in copy.deepcopy(
        bp_export_records
    ):
        before_sbp, before_dbp = parse_bp_pair(
            record.get(
                "recent_calibration_before"
            )
        )

        after_sbp, after_dbp = parse_bp_pair(
            record.get(
                "recent_calibration_after"
            )
        )

        converted.append(
            {
                "date":
                    record.get("date"),

                "sbp":
                    parse_numeric_value(
                        record.get("sbp")
                    ),

                "sbp_measurement_time":
                    record.get(
                        "sbp_measurement_time"
                    ),

                "sbp_last_calibration_datetime":
                    record.get(
                        "sbp_last_calibration_datetime"
                    ),

                "dbp":
                    parse_numeric_value(
                        record.get("dbp")
                    ),

                "dbp_measurement_time":
                    record.get(
                        "dbp_measurement_time"
                    ),

                "dbp_last_calibration_datetime":
                    record.get(
                        "dbp_last_calibration_datetime"
                    ),

                "before_sbp":
                    before_sbp,

                "before_dbp":
                    before_dbp,

                "after_sbp":
                    after_sbp,

                "after_dbp":
                    after_dbp,

                "recent_calibration_datetime":
                    record.get(
                        "recent_calibration_datetime"
                    )
            }
        )

    return converted


def build_converted_hrv_records(all_hrv_records):
    """
    Return a converted deep copy of HRV records.

    All measurement fields are numeric only. Date remains unchanged.
    """

    converted = copy.deepcopy(
        all_hrv_records
    )

    for record in converted:
        for field in (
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
        ):
            record[field] = parse_numeric_value(
                record.get(field)
            )

    return converted


def build_converted_activity_records(
    all_activity_records
):
    """
    Return an analysis-ready deep copy of Activity records.

    - Unit-bearing measurement values become numeric only.
    - Duration values become numeric total minutes.
    - Date remains unchanged.
    """

    converted = copy.deepcopy(
        all_activity_records
    )

    duration_fields = {
        "activity_time",
        "activity_data_activity_time",
        "intensity_high",
        "intensity_low",
        "intensity_activity_time"
    }

    numeric_fields = {
        "activity_burn",
        "total_steps",
        "activity_data_total_steps",
        "activity_data_activity_burn",
        "walking_distance",
        "total_burn",
        "average_heart_rate",
        "steps_max",
        "steps_lowest",
        "steps",
        "heart_rate_average",
        "heart_rate_max",
        "heart_rate_lowest"
    }

    for record in converted:

        for field in duration_fields:
            record[
                field
            ] = duration_to_minutes(
                record.get(
                    field
                )
            )

        for field in numeric_fields:
            record[
                field
            ] = parse_numeric_value(
                record.get(
                    field
                )
            )

    return converted


def build_converted_body_energy_records(
    all_body_energy_records
):
    """
    Return an analysis-ready deep copy of Body Energy records.

    Missing app markers remain blank/None; exposed numeric values
    become int/float.
    """

    converted = copy.deepcopy(
        all_body_energy_records
    )

    numeric_fields = (
        set(
            BODY_ENERGY_FIELDS
        )
        - {
            "date"
        }
    )

    for record in converted:
        for field in numeric_fields:
            record[field] = (
                parse_numeric_value(
                    record.get(
                        field
                    )
                )
            )

    return converted


def build_converted_heart_health_records(
    all_heart_health_records
):
    """
    Return an analysis-ready deep copy of Heart Health records.

    BPM suffixes and other simple unit-bearing numeric values are
    converted to numeric cells.
    """

    converted = copy.deepcopy(
        all_heart_health_records
    )

    numeric_fields = (
        set(
            HEART_HEALTH_FIELDS
        )
        - {
            "date"
        }
    )

    for record in converted:
        for field in numeric_fields:
            record[field] = (
                parse_numeric_value(
                    record.get(
                        field
                    )
                )
            )

    return converted


def build_daily_sleep_export_records(
    all_sleep_records
):
    """
    Convert session-level extraction records into the requested
    spreadsheet shape: one row per date.

    Priority for core metrics:
        Sleep Apnea
        Sleep tracking
        Nap

    This lets a conditional Sleep Apnea detail page contribute
    the extra ODI/SpO2 fields while normal dates continue to use
    the existing Sleep tracking values.
    """

    records_by_date = {}

    for record in all_sleep_records:
        records_by_date.setdefault(
            record["date"],
            []
        ).append(
            record
        )

    rows = []

    for target_date in date_range(
        START_DATE,
        END_DATE
    ):
        date_text = (
            target_date.isoformat()
        )

        records = (
            records_by_date.get(
                date_text,
                []
            )
        )

        priority = {
            "sleep apnea": 0,
            "sleep tracking": 1,
            "nap": 2
        }

        ordered_records = sorted(
            records,
            key=lambda record:
                priority.get(
                    record.get(
                        "type",
                        ""
                    ).lower(),
                    99
                )
        )

        row = {
            field: None
            for field in SLEEP_TEMPLATE_FIELDS
        }

        row[
            "date"
        ] = date_text

        for field in (
            field
            for field in SLEEP_TEMPLATE_FIELDS
            if field
            not in {
                "date",
                "sleep_apnea_time_range",
                "nap_time_range"
            }
        ):
            for record in ordered_records:
                value = record.get(
                    field
                )

                if has_value(
                    value
                ):
                    row[
                        field
                    ] = value

                    break

        # Time ranges can come from any detail page on the day.
        row[
            "sleep_apnea_time_range"
        ] = combine_unique_text_values(
            ordered_records,
            "sleep_apnea_time_range"
        )

        row[
            "nap_time_range"
        ] = combine_unique_text_values(
            ordered_records,
            "nap_time_range"
        )

        rows.append(
            row
        )

    return rows
