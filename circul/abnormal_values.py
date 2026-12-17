"""Build the conditional Abnormal Values dataset from already-extracted records.

This module is intentionally downstream-only: it does not navigate the app and
it does not modify any extractor.  It evaluates the current project records
against the four study rules requested for the first abnormal-value feature:

- Average sleep heart rate >= 90 bpm
- Systolic blood pressure >= 140 mmHg
- Diastolic blood pressure >= 90 mmHg
- Average sleep SpO2 <= 95%

Only normal Sleep Tracking detail is used for sleep HR / SpO2 so Activity and
Heart Health heart-rate values cannot accidentally trigger a sleep alert.
Missing values (None, blank, "--", "N/A") are ignored.
"""

from __future__ import annotations

import re


ABNORMAL_VALUE_HEADERS = {
    "date": "Date",
    "measurement_time": "Measurement Time",
    "variable": "Variable",
    "value": "Value",
    "unit": "Unit",
    "threshold": "Threshold",
    "source": "Source",
    "status": "Status",
    "note": "Note",
}

ABNORMAL_VALUE_FIELDS = list(ABNORMAL_VALUE_HEADERS)


SLEEP_AVG_HR_THRESHOLD = 90.0
SBP_THRESHOLD = 140.0
DBP_THRESHOLD = 90.0
SLEEP_SPO2_THRESHOLD = 95.0


_MISSING_TEXT = {
    "",
    "--",
    "-",
    "n/a",
    "na",
    "none",
    "null",
}


def _to_number(value):
    """Return the first numeric value, or None for unavailable display values."""

    if value is None:
        return None

    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()

    if text.lower() in _MISSING_TEXT:
        return None

    match = re.search(r"[-+]?\d+(?:\.\d+)?", text.replace(",", ""))

    if not match:
        return None

    try:
        return float(match.group(0))
    except ValueError:
        return None


def _display_number(number):
    if number is None:
        return None

    if float(number).is_integer():
        return int(number)

    return round(float(number), 4)


def _add_record(records, seen, *, date, measurement_time, variable, value,
                unit, threshold, source, note=""):
    key = (
        str(date or ""),
        str(measurement_time or ""),
        variable,
        float(value),
        source,
    )

    if key in seen:
        return

    seen.add(key)
    records.append(
        {
            "date": date,
            "measurement_time": measurement_time or "",
            "variable": variable,
            "value": _display_number(value),
            "unit": unit,
            "threshold": threshold,
            "source": source,
            "status": "Abnormal",
            "note": note,
        }
    )


def build_abnormal_value_records(all_bp_records, all_sleep_records):
    """Return one row per detected abnormal value.

    The output is deliberately long-form: if one BP forecast has both an
    abnormal SBP and DBP, it produces two rows.  This structure is also a clean
    future input for Power Automate / alert queues.
    """

    records = []
    seen = set()

    # ------------------------------------------------------------------
    # Blood pressure
    # ------------------------------------------------------------------
    for record in all_bp_records or []:
        date_text = record.get("date")

        sbp = _to_number(record.get("sbp"))
        if sbp is not None and sbp >= SBP_THRESHOLD:
            _add_record(
                records,
                seen,
                date=date_text,
                measurement_time=(
                    record.get("sbp_measurement_time")
                    or record.get("time")
                    or ""
                ),
                variable="Systolic Blood Pressure",
                value=sbp,
                unit="mmHg",
                threshold="≥ 140 mmHg",
                source="BP Forecast",
            )

        dbp = _to_number(record.get("dbp"))
        if dbp is not None and dbp >= DBP_THRESHOLD:
            _add_record(
                records,
                seen,
                date=date_text,
                measurement_time=(
                    record.get("dbp_measurement_time")
                    or record.get("time")
                    or ""
                ),
                variable="Diastolic Blood Pressure",
                value=dbp,
                unit="mmHg",
                threshold="≥ 90 mmHg",
                source="BP Forecast",
            )

    # ------------------------------------------------------------------
    # Sleep-only HR and oxygen saturation
    # ------------------------------------------------------------------
    # Sleep Apnea detail can expose overlapping sleep metrics.  Restricting this
    # feature to the normal Sleep Tracking record prevents duplicate alerts and
    # enforces the requested "average heart rate during sleep" source.
    for record in all_sleep_records or []:
        record_type = str(record.get("type") or "").strip().lower()

        if record_type != "sleep tracking":
            continue

        date_text = record.get("date")
        sleep_time = record.get("time") or ""

        sleep_hr = _to_number(record.get("hr_avg"))
        if sleep_hr is not None and sleep_hr >= SLEEP_AVG_HR_THRESHOLD:
            _add_record(
                records,
                seen,
                date=date_text,
                measurement_time=sleep_time,
                variable="Average Sleep Heart Rate",
                value=sleep_hr,
                unit="bpm",
                threshold="≥ 90 bpm",
                source="Sleep Detail",
            )

        spo2 = _to_number(record.get("avg_spo2"))
        if spo2 is not None and spo2 <= SLEEP_SPO2_THRESHOLD:
            _add_record(
                records,
                seen,
                date=date_text,
                measurement_time=sleep_time,
                variable="Average Sleep SpO2",
                value=spo2,
                unit="%",
                threshold="≤ 95%",
                source="Sleep Detail",
                note=(
                    "SpO2 is flagged only when a value is available; "
                    "missing patient-selected SpO2 data is ignored."
                ),
            )

    records.sort(
        key=lambda item: (
            str(item.get("date") or ""),
            str(item.get("measurement_time") or ""),
            str(item.get("variable") or ""),
        )
    )

    return records


def print_abnormal_value_summary(records):
    records = records or []

    print("\n" + "=" * 70)
    print("ABNORMAL VALUES")
    print("=" * 70)

    if not records:
        print("No abnormal values detected. Abnormal Values tab will not be created.")
        return

    counts = {}
    for record in records:
        variable = record.get("variable") or "Unknown"
        counts[variable] = counts.get(variable, 0) + 1

    print(f"Total abnormal values detected: {len(records)}")
    for variable in sorted(counts):
        print(f"  {variable}: {counts[variable]}")
