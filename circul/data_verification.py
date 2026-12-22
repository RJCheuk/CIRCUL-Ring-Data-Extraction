"""Cross-check the original CIRCUL extraction against Insight All.

This module is intentionally read-only with respect to extraction.  It does not
navigate the app and does not change any extractor.  It receives the records
already produced by the stable extraction phases and compares only fields whose
semantics are known to match an Insight All field.

The normal batch workflow calls :func:`build_data_verification_records`
immediately after Insight All extraction.  Excel export then writes only actual
problems (MISMATCH / ORIGINAL_ONLY / INSIGHT_ONLY) to the visible
``Data Verification`` worksheet while keeping summary counts for the full check.

Known custom-chart-only or semantically different fields are deliberately not
forced into comparisons.  Examples include Activity radar percentages, HRV
Base, and the Heart Health summary HR values that do not match the dedicated
HHP detail metrics.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

from .conversion import build_daily_sleep_export_records


VERIFICATION_STATUSES = (
    "MATCH",
    "MISMATCH",
    "ORIGINAL_ONLY",
    "INSIGHT_ONLY",
    "NO_DATA",
    "NOT_COMPARABLE",
)

DISCREPANCY_STATUSES = {
    "MISMATCH",
    "ORIGINAL_ONLY",
    "INSIGHT_ONLY",
}

DATA_VERIFICATION_FIELDS = [
    "date",
    "section",
    "variable",
    "original_value",
    "insight_value",
    "difference",
    "unit",
    "status",
    "note",
    # Metadata used by the optional workbook refresh/test path.
    "original_field",
    "insight_field",
    "normalizer",
    "tolerance",
    "missing_policy",
]

DATA_VERIFICATION_HEADERS = {
    "date": "Date",
    "section": "Section",
    "variable": "Variable",
    "original_value": "Original Value",
    "insight_value": "Insight Value",
    "difference": "Difference (Insight - Original)",
    "unit": "Unit",
    "status": "Status",
    "note": "Note",
}


# ---------------------------------------------------------------------------
# Comparison specification
# ---------------------------------------------------------------------------
#
# ``missing_policy``:
#   flag             - one side missing is a discrepancy.
#   optional         - if either side is missing, mark NOT_COMPARABLE instead.
#   not_comparable   - intentionally skip this comparison for the current
#                      record because the two sources represent different
#                      semantic scopes (for example main-sleep session vs
#                      daily aggregate when a Nap exists).
#
# ``normalizer``:
#   numeric        - first numeric value (units/status text ignored).
#   duration       - total minutes from values such as 1h2min / 36min.
#   ratio_numeric  - numeric value to the left of '/' (2734/6000 -> 2734).
#   ratio_duration - duration to the left of '/' (20min/3h0min -> 20).
#   time           - HH:MM from strings such as 10/10 21:02.
#
# Only semantically equivalent fields are included.  This prevents a green
# verification result from being created by comparing two different metrics.

VERIFICATION_SPECS = [
    # ------------------------------------------------------------------
    # Sleep
    # ------------------------------------------------------------------
    {
        "section": "Sleep",
        "variable": "Suggested sleep duration",
        "source": "sleep",
        "original_field": "sleep_duration_time",
        "insight_field": "sleep_suggestion_sleep_duration",
        "normalizer": "duration",
        "unit": "min",
        "note": (
            "Primary sleep_duration_time is the Sleep Debt / suggestion value; "
            "it is compared with Insight Today's suggestion: Sleep Duration, "
            "not with the top-level daily Sleep duration."
        ),
    },
    {
        "section": "Sleep",
        "variable": "Still needed",
        "source": "sleep",
        "original_field": "still_needed_time",
        "insight_field": "sleep_still_needed",
        "normalizer": "duration",
        "unit": "min",
        # The current Metrics UI does not expose this value in either the
        # Sleep summary or Detail Sleep Information hierarchy, so a one-sided
        # blank is an expected UI limitation rather than an extraction error.
        "missing_policy": "optional",
        "note": (
            "Current Metrics UI does not expose Still Needed Time; "
            "blank is expected and is not imputed."
        ),
    },
    {
        "section": "Sleep",
        "variable": "Time asleep",
        "source": "sleep",
        "original_field": "time_asleep",
        "insight_field": "sleep_asleep_time",
        "normalizer": "duration",
        "unit": "min",
    },
    {
        "section": "Sleep",
        "variable": "Awake time",
        "source": "sleep",
        "original_field": "awake_duration",
        "insight_field": "sleep_awake_time",
        "normalizer": "duration",
        "unit": "min",
    },
    {
        "section": "Sleep",
        "variable": "REM time",
        "source": "sleep",
        "original_field": "rem_duration",
        "insight_field": "sleep_rem_time",
        "normalizer": "duration",
        "unit": "min",
    },
    {
        "section": "Sleep",
        "variable": "Light time",
        "source": "sleep",
        "original_field": "light_duration",
        "insight_field": "sleep_light_time",
        "normalizer": "duration",
        "unit": "min",
    },
    {
        "section": "Sleep",
        "variable": "Deep time",
        "source": "sleep",
        "original_field": "deep_duration",
        "insight_field": "sleep_deep_time",
        "normalizer": "duration",
        "unit": "min",
    },
    {
        "section": "Sleep",
        "variable": "Average HR",
        "source": "sleep",
        "original_field": "hr_avg",
        "insight_field": "sleep_avg_hr",
        "normalizer": "numeric",
        "unit": "bpm",
    },
    {
        "section": "Sleep",
        "variable": "Maximum HR",
        "source": "sleep",
        "original_field": "hr_max",
        "insight_field": "sleep_max_hr",
        "normalizer": "numeric",
        "unit": "bpm",
    },
    {
        "section": "Sleep",
        "variable": "Average SpO2",
        "source": "sleep",
        "original_field": "avg_spo2",
        "insight_field": "sleep_avg_spo2",
        "normalizer": "numeric",
        "unit": "%",
    },

    # ------------------------------------------------------------------
    # Activity
    # ------------------------------------------------------------------
    # The three radar percentages are custom-drawn and the current Insight All
    # values are derived from the expanded progress rows, so they are not an
    # independent verification source.  Compare the underlying actual values.
    {
        "section": "Activity",
        "variable": "Activity time",
        "source": "activity",
        "original_field": "activity_time",
        "insight_field": "activity_duration",
        "normalizer": "ratio_duration",
        "unit": "min",
    },
    {
        "section": "Activity",
        "variable": "Steps",
        "source": "activity",
        "original_field": "total_steps",
        "insight_field": "activity_steps",
        "normalizer": "ratio_numeric",
        "unit": "count",
    },
    {
        "section": "Activity",
        "variable": "Activity calories",
        "source": "activity",
        "original_field": "activity_burn",
        "insight_field": "activity_calories",
        "normalizer": "ratio_numeric",
        "unit": "kcal",
    },

    # ------------------------------------------------------------------
    # Body Energy
    # ------------------------------------------------------------------
    {
        "section": "Body Energy",
        "variable": "Body Energy",
        "source": "body_energy",
        "original_field": "body_energy",
        "insight_field": "body_energy_score",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Maximum",
        "source": "body_energy",
        "original_field": "maximum",
        "insight_field": "body_energy_maximum",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Minimum",
        "source": "body_energy",
        "original_field": "minimum",
        "insight_field": "body_energy_minimum",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Restored",
        "source": "body_energy",
        "original_field": "restored",
        "insight_field": "body_energy_restored",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Expended",
        "source": "body_energy",
        "original_field": "expended",
        "insight_field": "body_energy_expended",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Max mental stress",
        "source": "body_energy",
        "original_field": "max_mental_stress",
        "insight_field": "body_energy_max_mental_stress",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Mean mental stress",
        "source": "body_energy",
        "original_field": "mean_mental_stress",
        "insight_field": "body_energy_mean_mental_stress",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Max physical stress",
        "source": "body_energy",
        "original_field": "max_physical_stress",
        "insight_field": "body_energy_max_physical_stress",
        "normalizer": "numeric",
    },
    {
        "section": "Body Energy",
        "variable": "Mean physical stress",
        "source": "body_energy",
        "original_field": "mean_physical_stress",
        "insight_field": "body_energy_mean_physical_stress",
        "normalizer": "numeric",
    },

    # ------------------------------------------------------------------
    # HRV
    # ------------------------------------------------------------------
    {
        "section": "HRV",
        "variable": "SDNN",
        "source": "hrv",
        "original_field": "sdnn",
        "insight_field": "hrv_sdnn",
        "normalizer": "numeric",
        "unit": "ms",
    },
    {
        "section": "HRV",
        "variable": "SDANN",
        "source": "hrv",
        "original_field": "sdann",
        "insight_field": "hrv_sdann",
        "normalizer": "numeric",
        "unit": "ms",
    },
    {
        "section": "HRV",
        "variable": "RMSSD",
        "source": "hrv",
        "original_field": "rmssd",
        "insight_field": "hrv_rmssd",
        "normalizer": "numeric",
        "unit": "ms",
    },
    {
        "section": "HRV",
        "variable": "HFP",
        "source": "hrv",
        "original_field": "hfp",
        "insight_field": "hrv_hfp",
        "normalizer": "numeric",
    },
    {
        "section": "HRV",
        "variable": "LFP",
        "source": "hrv",
        "original_field": "lfp",
        "insight_field": "hrv_lfp",
        "normalizer": "numeric",
    },
    {
        "section": "HRV",
        "variable": "LF/HF",
        "source": "hrv",
        "original_field": "lf_hf",
        "insight_field": "hrv_hf_lf",
        "normalizer": "numeric",
    },

    # ------------------------------------------------------------------
    # Sleep Apnea
    # ------------------------------------------------------------------
    {
        "section": "Sleep Apnea",
        "variable": "ODI",
        "source": "sleep",
        "original_field": "odi",
        "insight_field": "sleep_apnea_odi",
        "normalizer": "numeric",
    },
    {
        "section": "Sleep Apnea",
        "variable": "Events count",
        "source": "sleep",
        "original_field": "apnea_counts",
        "insight_field": "sleep_apnea_events_count",
        "normalizer": "numeric",
        "unit": "count",
    },

    # ------------------------------------------------------------------
    # Heart Health Predictions
    # ------------------------------------------------------------------
    {
        "section": "Heart Health Predictions",
        "variable": "Score",
        "source": "heart_health",
        "original_field": "score_number",
        "insight_field": "heart_health_score",
        # Insight may display "93 Good" while the dedicated HHP detail stores 93.
        "normalizer": "numeric",
    },
    {
        "section": "Heart Health Predictions",
        "variable": "Average HR trend average",
        "source": "heart_health",
        "original_field": "average_hr_average",
        "insight_field": "heart_health_average",
        "normalizer": "numeric",
        "unit": "bpm",
        # Probe testing confirmed the Insight chart's "Avg xx" is custom-drawn
        # and may not be exposed.  Compare it if a value becomes available, but
        # do not create a false discrepancy while the field is structurally blank.
        "missing_policy": "optional",
        "note": "Insight chart Average is custom-drawn and may be unavailable to UIAutomator2.",
    },

    # ------------------------------------------------------------------
    # BP Forecasts
    # ------------------------------------------------------------------
    {
        "section": "BP Forecasts",
        "variable": "Measurement time",
        "source": "bp",
        "original_field": "sbp_measurement_time",
        "insight_field": "bp_forecast_measurement_time",
        "normalizer": "time",
    },
    {
        "section": "BP Forecasts",
        "variable": "SBP",
        "source": "bp",
        "original_field": "sbp",
        "insight_field": "bp_forecast_sbp",
        "normalizer": "numeric",
        "unit": "mmHg",
    },
    {
        "section": "BP Forecasts",
        "variable": "DBP",
        "source": "bp",
        "original_field": "dbp",
        "insight_field": "bp_forecast_dbp",
        "normalizer": "numeric",
        "unit": "mmHg",
    },
]


# Sleep-stage values in the dedicated Sleep Detail represent the main sleep
# session.  When a Nap exists on the same date, Insight's Sleep stage summary
# can represent a daily aggregate that includes that Nap.  Comparing those two
# scopes directly creates false mismatches, so these fields are intentionally
# excluded only for Nap dates.
_SLEEP_STAGE_FIELDS_SCOPE_SENSITIVE_WITH_NAP = {
    "time_asleep",
    "awake_duration",
    "rem_duration",
    "light_duration",
    "deep_duration",
}

_NAP_SCOPE_NOTE = (
    "Not compared because a Nap exists on this date: Original Sleep Detail "
    "represents the main sleep session, while Insight Sleep stage totals may "
    "represent a daily aggregate including Nap sleep."
)


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

_MISSING_TEXT = {
    "",
    "--",
    "n/a",
    "na",
    "none",
    "null",
}


def _raw_missing(value):
    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    text = str(value).strip()

    if text.lower() in _MISSING_TEXT:
        return True

    # CIRCUL also uses markers such as --ms, --%, --bpm.
    if re.fullmatch(r"--(?:[A-Za-z%°²/]+)?", text):
        return True

    return False


def _normalize_numeric(value):
    if _raw_missing(value):
        return None

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    match = re.search(r"[-+]?\d+(?:\.\d+)?", str(value))

    if not match:
        return None

    return float(match.group(0))


def _normalize_duration(value):
    if _raw_missing(value):
        return None

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    text = str(value).strip().lower().replace(" ", "")

    # Pure numeric durations are already treated as minutes.
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", text):
        return float(text)

    hours_match = re.search(r"([-+]?\d+(?:\.\d+)?)h", text)
    minutes_match = re.search(r"([-+]?\d+(?:\.\d+)?)min", text)

    if not hours_match and not minutes_match:
        return None

    hours = float(hours_match.group(1)) if hours_match else 0.0
    minutes = float(minutes_match.group(1)) if minutes_match else 0.0

    return hours * 60.0 + minutes


def _left_of_ratio(value):
    if _raw_missing(value):
        return None
    return str(value).split("/", 1)[0].strip()


def _normalize_ratio_numeric(value):
    return _normalize_numeric(_left_of_ratio(value))


def _normalize_ratio_duration(value):
    return _normalize_duration(_left_of_ratio(value))


def _normalize_time(value):
    if _raw_missing(value):
        return None

    matches = re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", str(value))

    if not matches:
        return None

    hour, minute = matches[-1]
    return f"{int(hour):02d}:{minute}"


def normalize_verification_value(value, normalizer):
    if normalizer == "numeric":
        return _normalize_numeric(value)
    if normalizer == "duration":
        return _normalize_duration(value)
    if normalizer == "ratio_numeric":
        return _normalize_ratio_numeric(value)
    if normalizer == "ratio_duration":
        return _normalize_ratio_duration(value)
    if normalizer == "time":
        return _normalize_time(value)

    raise ValueError(f"Unsupported verification normalizer: {normalizer}")


# ---------------------------------------------------------------------------
# Record selection
# ---------------------------------------------------------------------------


def _index_first_by_date(records):
    index = {}

    for record in records or []:
        date_text = str(record.get("date") or "").strip()
        if date_text and date_text not in index:
            index[date_text] = record

    return index


def _bp_records_by_date(records):
    grouped = defaultdict(list)

    for record in records or []:
        date_text = str(record.get("date") or "").strip()
        if not date_text:
            continue

        if str(record.get("type") or "").strip().lower() not in {
            "",
            "bp forecast",
        }:
            continue

        grouped[date_text].append(record)

    return grouped


def _select_bp_record(records, insight_record):
    """Select the BP forecast represented by one Insight All snapshot.

    When a date contains multiple BP forecasts, match the Insight measurement
    time to the primary record.  If the Insight time is unavailable and more
    than one primary BP record exists, comparison is ambiguous and is skipped.
    """

    records = list(records or [])

    if not records:
        return None, ""

    insight_time = _normalize_time(
        (insight_record or {}).get("bp_forecast_measurement_time")
    )

    if insight_time:
        for record in records:
            primary_time = _normalize_time(
                record.get("sbp_measurement_time")
                or record.get("dbp_measurement_time")
                or record.get("time")
            )

            if primary_time == insight_time:
                return record, ""

    if len(records) == 1:
        return records[0], ""

    return (
        None,
        "Multiple BP Forecast records exist for this date and Insight measurement time could not uniquely identify one.",
    )


# ---------------------------------------------------------------------------
# Pair comparison
# ---------------------------------------------------------------------------


def _format_difference(original_norm, insight_norm, unit):
    if not isinstance(original_norm, (int, float)):
        return None
    if not isinstance(insight_norm, (int, float)):
        return None

    difference = insight_norm - original_norm

    if abs(difference) < 1e-12:
        difference = 0.0

    text = f"{difference:+.6f}".rstrip("0").rstrip(".")

    if text in {"+0", "-0"}:
        text = "0"

    return f"{text} {unit}".strip()


def compare_verification_pair(
    *,
    date_text,
    spec,
    original_value,
    insight_value,
    extra_note="",
):
    normalizer = spec["normalizer"]
    tolerance = float(spec.get("tolerance", 1e-6))
    missing_policy = spec.get("missing_policy", "flag")
    unit = spec.get("unit", "")

    original_missing = _raw_missing(original_value)
    insight_missing = _raw_missing(insight_value)

    original_norm = normalize_verification_value(
        original_value,
        normalizer,
    )
    insight_norm = normalize_verification_value(
        insight_value,
        normalizer,
    )

    note_parts = [
        value
        for value in (
            spec.get("note", ""),
            extra_note,
        )
        if value
    ]

    if missing_policy == "not_comparable":
        status = "NOT_COMPARABLE"

    elif original_missing and insight_missing:
        status = "NO_DATA"

    elif missing_policy == "optional" and (
        original_missing or insight_missing
    ):
        status = "NOT_COMPARABLE"

    elif original_missing:
        status = "INSIGHT_ONLY"

    elif insight_missing:
        status = "ORIGINAL_ONLY"

    elif original_norm is None or insight_norm is None:
        status = "MISMATCH"
        note_parts.append(
            "At least one displayed value could not be normalized for comparison."
        )

    elif isinstance(original_norm, (int, float)) and isinstance(
        insight_norm,
        (int, float),
    ):
        status = (
            "MATCH"
            if abs(float(original_norm) - float(insight_norm)) <= tolerance
            else "MISMATCH"
        )

    else:
        status = "MATCH" if original_norm == insight_norm else "MISMATCH"

    return {
        "date": date_text,
        "section": spec["section"],
        "variable": spec["variable"],
        "original_value": original_value,
        "insight_value": insight_value,
        "difference": (
            _format_difference(original_norm, insight_norm, unit)
            if status == "MISMATCH"
            else None
        ),
        "unit": unit or None,
        "status": status,
        "note": " ".join(note_parts) or None,
        "original_field": spec["original_field"],
        "insight_field": spec["insight_field"],
        "normalizer": normalizer,
        "tolerance": tolerance,
        "missing_policy": missing_policy,
    }


# ---------------------------------------------------------------------------
# Public batch API
# ---------------------------------------------------------------------------


def build_data_verification_records(
    *,
    all_bp_records,
    all_sleep_records,
    all_hrv_records,
    all_activity_records,
    all_body_energy_records,
    all_heart_health_records,
    all_insight_all_records,
):
    """Compare every semantically aligned primary/Insight All field.

    Returns one record for every configured comparison, including MATCH and
    NO_DATA.  Excel export decides which statuses should be visible as actual
    discrepancies.
    """

    sleep_records = build_daily_sleep_export_records(
        all_sleep_records or []
    )

    primary_indexes = {
        "sleep": _index_first_by_date(sleep_records),
        "hrv": _index_first_by_date(all_hrv_records),
        "activity": _index_first_by_date(all_activity_records),
        "body_energy": _index_first_by_date(all_body_energy_records),
        "heart_health": _index_first_by_date(all_heart_health_records),
    }

    bp_index = _bp_records_by_date(all_bp_records)
    insight_index = _index_first_by_date(all_insight_all_records)

    all_dates = sorted(
        {
            *insight_index.keys(),
            *primary_indexes["sleep"].keys(),
            *primary_indexes["hrv"].keys(),
            *primary_indexes["activity"].keys(),
            *primary_indexes["body_energy"].keys(),
            *primary_indexes["heart_health"].keys(),
            *bp_index.keys(),
        }
    )

    records = []

    print("\n" + "#" * 70)
    print("STARTING DATA VERIFICATION")
    print("#" * 70)

    for date_text in all_dates:
        insight_record = insight_index.get(date_text, {})

        bp_record, bp_note = _select_bp_record(
            bp_index.get(date_text, []),
            insight_record,
        )

        source_records = {
            **{
                source: index.get(date_text)
                for source, index in primary_indexes.items()
            },
            "bp": bp_record,
        }

        for spec in VERIFICATION_SPECS:
            original_record = source_records.get(spec["source"]) or {}
            compare_spec = dict(spec)

            extra_note = ""
            if spec["source"] == "bp" and bp_record is None and bp_note:
                extra_note = bp_note

            # Sleep Detail stage values describe the main sleep session.  On a
            # date that also contains a Nap, Insight's Sleep stage values can be
            # daily aggregates including that Nap.  Treat those pairs as
            # semantically different instead of reporting false mismatches.
            if (
                spec["source"] == "sleep"
                and spec["original_field"]
                in _SLEEP_STAGE_FIELDS_SCOPE_SENSITIVE_WITH_NAP
                and not _raw_missing(original_record.get("nap_time_range"))
            ):
                compare_spec["missing_policy"] = "not_comparable"
                extra_note = " ".join(
                    part
                    for part in (extra_note, _NAP_SCOPE_NOTE)
                    if part
                )

            record = compare_verification_pair(
                date_text=date_text,
                spec=compare_spec,
                original_value=original_record.get(spec["original_field"]),
                insight_value=insight_record.get(spec["insight_field"]),
                extra_note=extra_note,
            )

            # If BP matching is ambiguous, do not report three false missing-value
            # discrepancies.  Preserve the row for audit as NOT_COMPARABLE.
            if spec["source"] == "bp" and bp_record is None and bp_note:
                record["status"] = "NOT_COMPARABLE"

            records.append(record)

    print_verification_summary(records)
    return records


def verification_summary(records):
    counts = Counter(
        record.get("status")
        for record in records or []
    )

    comparable = sum(
        counts.get(status, 0)
        for status in (
            "MATCH",
            "MISMATCH",
            "ORIGINAL_ONLY",
            "INSIGHT_ONLY",
        )
    )

    discrepancies = sum(
        counts.get(status, 0)
        for status in DISCREPANCY_STATUSES
    )

    return {
        "total_checks": len(records or []),
        "comparable_checks": comparable,
        "matched": counts.get("MATCH", 0),
        "discrepancies": discrepancies,
        "no_data": counts.get("NO_DATA", 0),
        "not_comparable": counts.get("NOT_COMPARABLE", 0),
        "status_counts": dict(counts),
    }


def print_verification_summary(records):
    summary = verification_summary(records)

    print("\nData Verification summary:")
    print(f"  Total configured checks: {summary['total_checks']}")
    print(f"  Comparable checks: {summary['comparable_checks']}")
    print(f"  Matched: {summary['matched']}")
    print(f"  Discrepancies: {summary['discrepancies']}")
    print(f"  No data on both sides: {summary['no_data']}")
    print(f"  Not comparable / expected unavailable: {summary['not_comparable']}")

    issues = [
        record
        for record in records or []
        if record.get("status") in DISCREPANCY_STATUSES
    ]

    if not issues:
        print("  No discrepancies detected.")
        return

    print("\nVerification discrepancies:")

    for record in issues:
        print(
            f"  {record['status']} "
            f"[{record['date']}][{record['section']}][{record['variable']}] "
            f"Original={record.get('original_value')!r} | "
            f"Insight={record.get('insight_value')!r}"
        )


__all__ = [
    "DATA_VERIFICATION_FIELDS",
    "DATA_VERIFICATION_HEADERS",
    "DISCREPANCY_STATUSES",
    "VERIFICATION_SPECS",
    "VERIFICATION_STATUSES",
    "build_data_verification_records",
    "compare_verification_pair",
    "normalize_verification_value",
    "print_verification_summary",
    "refresh_data_verification_workbook",
    "verification_summary",
]

# ---------------------------------------------------------------------------
# Optional workbook refresh path for the boss-requested manual mismatch test
# ---------------------------------------------------------------------------
# Normal extraction already verifies values in memory.  The helpers below let a
# reviewer manually edit a value in the exported ``insight_all`` worksheet,
# save the workbook, then refresh Data Verification without rerunning Appium.

INSIGHT_FIELD_HEADERS = {
    "sleep_sleep_duration": "Sleep: Sleep duration",
    "sleep_suggestion_sleep_duration": "Today's suggestion: Sleep Duration",
    "sleep_still_needed": "Sleep: Still needed",
    "sleep_asleep_time": "Asleep time",
    "sleep_awake_time": "Awake time",
    "sleep_rem_time": "REM time",
    "sleep_light_time": "Light time",
    "sleep_deep_time": "Deep time",
    "sleep_avg_hr": "Avg HR",
    "sleep_max_hr": "Max HR",
    "sleep_avg_spo2": "Avg SpO2",
    "activity_duration": "Duration",
    "activity_steps": "Steps",
    "activity_calories": "Calories",
    "body_energy_score": "Body Energy - Score / Value",
    "body_energy_maximum": "Maximum",
    "body_energy_minimum": "Minimum",
    "body_energy_restored": "Restored",
    "body_energy_expended": "Expended",
    "body_energy_max_mental_stress": "Max mental stress",
    "body_energy_mean_mental_stress": "Mean mental stress",
    "body_energy_max_physical_stress": "Max physical stress",
    "body_energy_mean_physical_stress": "Mean physical stress",
    "hrv_sdnn": "SDNN",
    "hrv_sdann": "SDANN",
    "hrv_rmssd": "RMSSD",
    "hrv_hfp": "HFP",
    "hrv_lfp": "LFP",
    "hrv_hf_lf": "HF/LF",
    "sleep_apnea_odi": "ODI",
    "sleep_apnea_events_count": "Events count",
    "heart_health_score": "Heart Health Predictions: Score",
    "heart_health_average": "Heart Health Predictions: Average",
    "bp_forecast_measurement_time": "BP Forecasts: Measurement time",
    "bp_forecast_sbp": "BP Forecasts: SBP",
    "bp_forecast_dbp": "BP Forecasts: DBP",
}

BASELINE_SHEET_NAME = "Verification Baseline"


def _find_insight_cell_value(worksheet, section, date_text, insight_field):
    """Read one current value from the vertically blocked insight_all sheet."""

    wanted_header = INSIGHT_FIELD_HEADERS.get(insight_field)

    if not wanted_header:
        return None

    section_row = None

    for row in range(1, worksheet.max_row + 1):
        if str(worksheet.cell(row=row, column=1).value or "").strip() == section:
            section_row = row
            break

    if section_row is None:
        return None

    header_row = section_row + 1
    date_col = None
    value_col = None

    for column in range(1, worksheet.max_column + 1):
        header = str(
            worksheet.cell(row=header_row, column=column).value or ""
        ).strip()

        if header == "Date":
            date_col = column
        if header == wanted_header:
            value_col = column

    if date_col is None or value_col is None:
        return None

    row = header_row + 1

    while row <= worksheet.max_row:
        current_date = worksheet.cell(row=row, column=date_col).value

        # A blank Date marks the end of this section's data block.
        if current_date in {None, ""}:
            break

        if str(current_date).strip() == str(date_text).strip():
            return worksheet.cell(row=row, column=value_col).value

        row += 1

    return None


def _write_refreshed_verification_sheet(workbook, records):
    """Rebuild Data Verification in-place using openpyxl for manual QA tests."""

    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    if "Data Verification" in workbook.sheetnames:
        old_sheet = workbook["Data Verification"]
        workbook.remove(old_sheet)

    worksheet = workbook.create_sheet("Data Verification")
    summary = verification_summary(records)

    title_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
    header_fill = PatternFill(fill_type="solid", fgColor="5B9BD5")
    mismatch_fill = PatternFill(fill_type="solid", fgColor="F4CCCC")
    missing_fill = PatternFill(fill_type="solid", fgColor="FCE5CD")
    match_fill = PatternFill(fill_type="solid", fgColor="D9EAD3")
    thin = Side(style="thin", color="B7B7B7")
    border = Border(top=thin, bottom=thin, left=thin, right=thin)

    worksheet["A1"] = "Data Verification Summary"
    worksheet["A1"].font = Font(bold=True, size=13)
    worksheet["A1"].fill = title_fill
    worksheet.merge_cells("A1:B1")

    summary_rows = [
        ("Total configured checks", summary["total_checks"]),
        ("Comparable checks", summary["comparable_checks"]),
        ("Matched", summary["matched"]),
        ("Discrepancies", summary["discrepancies"]),
        ("No data on both sides", summary["no_data"]),
        ("Not comparable / expected unavailable", summary["not_comparable"]),
    ]

    worksheet.append(["Metric", "Count"])

    for cell in worksheet[2][:2]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.border = border

    for metric, count in summary_rows:
        worksheet.append([metric, count])

    detail_title_row = len(summary_rows) + 4
    worksheet.cell(row=detail_title_row, column=1).value = "Discrepancies"
    worksheet.cell(row=detail_title_row, column=1).font = Font(bold=True, size=13)
    worksheet.cell(row=detail_title_row, column=1).fill = title_fill

    headers = [
        "Date",
        "Section",
        "Variable",
        "Original Value",
        "Insight Value",
        "Difference (Insight - Original)",
        "Unit",
        "Status",
        "Note",
    ]

    header_row = detail_title_row + 1

    for column, header in enumerate(headers, start=1):
        cell = worksheet.cell(row=header_row, column=column)
        cell.value = header
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.border = border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    issues = [
        record
        for record in records
        if record.get("status") in DISCREPANCY_STATUSES
    ]

    if not issues:
        issues = [
            {
                "date": "",
                "section": "",
                "variable": "No discrepancies detected.",
                "original_value": "",
                "insight_value": "",
                "difference": "",
                "unit": "",
                "status": "MATCH",
                "note": "All comparable extracted values matched.",
            }
        ]

    for record in issues:
        row_values = [
            record.get("date"),
            record.get("section"),
            record.get("variable"),
            record.get("original_value"),
            record.get("insight_value"),
            record.get("difference"),
            record.get("unit"),
            record.get("status"),
            record.get("note"),
        ]
        worksheet.append(row_values)
        row = worksheet.max_row
        status = record.get("status")

        if status == "MISMATCH":
            fill = mismatch_fill
        elif status in {"ORIGINAL_ONLY", "INSIGHT_ONLY"}:
            fill = missing_fill
        else:
            fill = match_fill

        for column in range(1, len(headers) + 1):
            cell = worksheet.cell(row=row, column=column)
            cell.border = border
            cell.fill = fill
            cell.alignment = Alignment(vertical="center")

    widths = {
        "A": 13,
        "B": 26,
        "C": 28,
        "D": 20,
        "E": 20,
        "F": 26,
        "G": 10,
        "H": 18,
        "I": 52,
    }

    for column, width in widths.items():
        worksheet.column_dimensions[column].width = width

    worksheet.freeze_panes = "A3"


def refresh_data_verification_workbook(workbook_path):
    """Refresh Data Verification after a reviewer edits ``insight_all``.

    This is a QA/testing helper only.  It uses the hidden Verification Baseline
    written during normal extraction, so Appium does not need to run again.
    """

    from openpyxl import load_workbook

    workbook = load_workbook(workbook_path)

    if BASELINE_SHEET_NAME not in workbook.sheetnames:
        raise RuntimeError(
            f"{BASELINE_SHEET_NAME!r} was not found. Re-export the workbook with the Data Verification feature first."
        )

    if "insight_all" not in workbook.sheetnames:
        raise RuntimeError("'insight_all' worksheet was not found.")

    baseline = workbook[BASELINE_SHEET_NAME]
    insight_sheet = workbook["insight_all"]

    headers = {
        str(cell.value or "").strip(): index
        for index, cell in enumerate(baseline[1], start=1)
    }

    required_headers = {
        "Date",
        "Section",
        "Variable",
        "Original Value",
        "Original Field",
        "Insight Field",
        "Normalizer",
        "Tolerance",
        "Missing Policy",
        "Unit",
        "Note",
    }

    missing_headers = required_headers - set(headers)

    if missing_headers:
        raise RuntimeError(
            "Verification Baseline is missing columns: "
            + ", ".join(sorted(missing_headers))
        )

    refreshed = []

    for row in range(2, baseline.max_row + 1):
        date_text = baseline.cell(row=row, column=headers["Date"]).value

        if date_text in {None, ""}:
            continue

        section = baseline.cell(row=row, column=headers["Section"]).value
        variable = baseline.cell(row=row, column=headers["Variable"]).value
        original_value = baseline.cell(row=row, column=headers["Original Value"]).value
        original_field = baseline.cell(row=row, column=headers["Original Field"]).value
        insight_field = baseline.cell(row=row, column=headers["Insight Field"]).value
        normalizer = baseline.cell(row=row, column=headers["Normalizer"]).value
        tolerance = baseline.cell(row=row, column=headers["Tolerance"]).value
        missing_policy = baseline.cell(row=row, column=headers["Missing Policy"]).value
        unit = baseline.cell(row=row, column=headers["Unit"]).value
        note = baseline.cell(row=row, column=headers["Note"]).value

        insight_value = _find_insight_cell_value(
            insight_sheet,
            str(section or ""),
            str(date_text),
            str(insight_field or ""),
        )

        spec = {
            "section": str(section or ""),
            "variable": str(variable or ""),
            "source": "baseline",
            "original_field": str(original_field or ""),
            "insight_field": str(insight_field or ""),
            "normalizer": str(normalizer or "numeric"),
            "tolerance": float(tolerance or 1e-6),
            "missing_policy": str(missing_policy or "flag"),
            "unit": str(unit or ""),
            "note": str(note or ""),
        }

        refreshed.append(
            compare_verification_pair(
                date_text=str(date_text),
                spec=spec,
                original_value=original_value,
                insight_value=insight_value,
            )
        )

    _write_refreshed_verification_sheet(workbook, refreshed)
    workbook.save(workbook_path)

    print_verification_summary(refreshed)
    print(f"Data Verification refreshed in: {workbook_path}")

    return refreshed


def _cli_main():
    import argparse

    parser = argparse.ArgumentParser(
        description=(
            "Refresh the Data Verification worksheet after manually editing "
            "the exported insight_all worksheet."
        )
    )
    parser.add_argument("workbook", help="Path to the exported CIRCUL .xlsx workbook")
    args = parser.parse_args()

    refresh_data_verification_workbook(args.workbook)


if __name__ == "__main__":
    _cli_main()
