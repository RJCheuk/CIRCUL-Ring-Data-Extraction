"""Adapters from the validated Metrics V3 result to the existing v11 outputs.

The Dec-2026 production requirement is Metrics-only:
    Metrics summary + Sleep / Activity / Body Energy / HRV / Sleep Apnea /
    BP Forecast / Workout / Nap detail.

This module converts that result into the stable record shapes already consumed
by excel_export.py, data_verification.py and abnormal_values.py.  No app
navigation happens here.
"""

from __future__ import annotations

import copy


COMPARABLE_SUMMARY_FIELDS = {
    # Sleep summary vs Sleep detail
    "sleep_suggestion_sleep_duration",

    # Activity summary vs Activity detail
    "activity_duration",
    "activity_steps",
    "activity_calories",

    # Body Energy summary vs Body Energy inline detail
    "body_energy_score",
    "body_energy_restored",
    "body_energy_expended",

    # BP Forecast summary card vs Metrics BP record
    "bp_forecast_measurement_time",
    "bp_forecast_sbp",
    "bp_forecast_dbp",
}


def _copy_record(value):
    return copy.deepcopy(value) if isinstance(value, dict) else {}


def _fill_missing_fields(target, source, mapping):
    """Copy detail values into empty legacy fields without overwriting data."""
    for target_field, source_field in mapping.items():
        if target.get(target_field) is None and source.get(source_field) is not None:
            target[target_field] = source[source_field]


def _good_status(record):
    return str((record or {}).get("status") or "").strip() in {
        "Extracted",
        "Partial",
    }


def _metrics_snapshot(summary, details):
    """One Excel-friendly snapshot using the legacy Insight-All field schema.

    Summary fields stay exactly as read from the Metrics cards.  Inline/detail
    fields are added only so the existing `insight_all` worksheet can continue
    to display the complete Metrics snapshot without changing excel_export.py.
    """
    snapshot = _copy_record(summary)

    # The Metrics summary and the Sleep detail page expose complementary
    # fields.  Preserve any summary value, then use the detail page for fields
    # that the legacy Insight-All schema still expects.
    sleep = _copy_record(details.get("sleep"))
    _fill_missing_fields(snapshot, sleep, {
        "sleep_wake_up": "wake_up",
        "sleep_awake_time": "awake_duration",
        "sleep_rem_time": "rem_duration",
        "sleep_light_time": "light_duration",
        "sleep_deep_time": "deep_duration",
        "sleep_asleep_time": "time_asleep",
        "sleep_max_hr": "hr_max",
        "sleep_avg_hr": "hr_avg",
        "sleep_avg_spo2": "avg_spo2",
        "sleep_recovery": "sleep_recovery",
    })
    if snapshot.get("sleep_nap_1") is None:
        snapshot["sleep_nap_1"] = sleep.get("nap_time_range")

    # Activity detail currently contains the raw activity metrics.  Keep the
    # existing summary cards authoritative, but allow detail values to fill
    # the same legacy fields when a summary value is absent.  Progress and
    # resting-calorie fields are intentionally not derived from raw values.
    activity = _copy_record(details.get("activity"))
    _fill_missing_fields(snapshot, activity, {
        "activity_duration": "activity_time",
        "activity_steps": "total_steps",
        "activity_calories": "activity_burn",
    })

    body = _copy_record(details.get("body_energy"))
    snapshot.update({
        "body_energy_maximum": body.get("maximum"),
        "body_energy_minimum": body.get("minimum"),
        "body_energy_restored": body.get("restored"),
        "body_energy_expended": body.get("expended"),
        "body_energy_max_mental_stress": body.get("max_mental_stress"),
        "body_energy_mean_mental_stress": body.get("mean_mental_stress"),
        "body_energy_max_physical_stress": body.get("max_physical_stress"),
        "body_energy_mean_physical_stress": body.get("mean_physical_stress"),
    })

    apnea = _copy_record(details.get("sleep_apnea"))
    for field in (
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
    ):
        snapshot[field] = apnea.get(field)

    # Keep the standalone HRV detail visible in the same snapshot worksheet,
    # but never overwrite an HRV value already read from the expanded Metrics
    # summary card.  The two pages can expose different statistical scopes.
    hrv = _copy_record(details.get("hrv"))
    _fill_missing_fields(snapshot, hrv, {
        "hrv_sdnn": "sdnn",
        "hrv_sdann": "sdann",
        "hrv_rmssd": "rmssd",
        "hrv_hfp": "hfp",
        "hrv_lfp": "lfp",
        "hrv_hf_lf": "lf_hf",
    })
    snapshot["hrv_summary_source"] = (
        "Metrics summary card"
        if any(
            summary.get(field) is not None
            for field in ("hrv_rmssd_change", "hrv_base", "sleep_hrv")
        )
        else None
    )
    snapshot["hrv_detail_source"] = (
        hrv.get("source") or "Metrics > HRV module"
        if hrv
        else None
    )

    snapshot["cards_found"] = summary.get(
        "cards_found",
        "sleep, activity, body_energy, hrv, sleep_apnea",
    )
    snapshot["status"] = summary.get("status", "Extracted")
    return snapshot


def _verification_summary(summary):
    """Build an *independent* summary-side record for Data Verification.

    Do not copy dedicated detail values into this record.  Only values actually
    displayed on the Metrics summary cards are exposed for comparison.

    The two Body Energy summary fields are remapped to the legacy comparison
    field names because the old verification engine expects those names.
    """
    record = _copy_record(summary)
    record["body_energy_restored"] = summary.get(
        "body_energy_restored_summary"
    )
    record["body_energy_expended"] = summary.get(
        "body_energy_expended_summary"
    )
    return record


def adapt_metrics_batch(metrics_records):
    """Convert Metrics V3 batch output to existing v11 record collections."""
    all_sleep_records = []
    all_hrv_records = []
    all_activity_records = []
    all_bp_records = []
    all_workout_summary_records = []
    all_workout_detail_records = []
    all_nap_detail_records = []
    all_body_energy_records = []
    all_insight_all_records = []
    verification_summary_records = []
    daily_counts = {}

    for day in metrics_records or []:
        date_text = day.get("date")
        summary = _copy_record(day.get("summary"))
        details = day.get("details") or {}
        nap_details = day.get("nap_details") or []

        summary["date"] = summary.get("date") or date_text

        sleep = _copy_record(details.get("sleep"))
        if sleep:
            sleep["date"] = sleep.get("date") or date_text
            sleep["type"] = "Sleep tracking"
            sleep["detail_status"] = (
                sleep.get("detail_status")
                or sleep.get("status")
                or "No Data"
            )
            all_sleep_records.append(sleep)

        sleep_apnea = _copy_record(details.get("sleep_apnea"))
        if sleep_apnea:
            sleep_apnea["date"] = sleep_apnea.get("date") or date_text
            sleep_apnea["type"] = "Sleep Apnea"
            all_sleep_records.append(sleep_apnea)

        hrv = _copy_record(details.get("hrv"))
        if hrv:
            hrv["date"] = hrv.get("date") or date_text
            all_hrv_records.append(hrv)

        activity = _copy_record(details.get("activity"))
        if activity:
            activity["date"] = activity.get("date") or date_text
            all_workout_summary_records.extend(
                activity.get("workout_summaries") or []
            )
            all_workout_detail_records.extend(
                activity.get("workout_details") or []
            )
            all_activity_records.append(activity)

        all_nap_detail_records.extend(nap_details)

        bp = _copy_record(details.get("bp_forecast"))
        bp_source = bp
        if not any(
            bp.get(field) not in {None, ""}
            for field in (
                "bp_forecast_sbp",
                "bp_forecast_dbp",
                "bp_forecast_measurement_time",
            )
        ):
            bp_source = summary
        bp_available = False
        if bp_source:
            bp_record = {
                "date": date_text,
                "sbp": bp_source.get("bp_forecast_sbp"),
                "sbp_measurement_time": bp_source.get(
                    "bp_forecast_measurement_time"
                ),
                "sbp_last_calibration_datetime": None,
                "dbp": bp_source.get("bp_forecast_dbp"),
                "dbp_measurement_time": bp_source.get(
                    "bp_forecast_measurement_time"
                ),
                "dbp_last_calibration_datetime": None,
                "recent_calibration_before": None,
                "recent_calibration_after": None,
                "recent_calibration_datetime": None,
                "detail_status": bp_source.get("status", "No Data"),
                "source": bp_source.get(
                    "source", "Metrics > BP Forecasts inline card"
                ),
            }
            if any(
                bp_record.get(field) not in {None, ""}
                for field in ("sbp", "dbp", "sbp_measurement_time")
            ):
                all_bp_records.append(bp_record)
                bp_available = True

        body = _copy_record(details.get("body_energy"))
        if body:
            body["date"] = body.get("date") or date_text
            body["body_energy"] = summary.get("body_energy_score")
            all_body_energy_records.append(body)

        all_insight_all_records.append(
            _metrics_snapshot(summary, details)
        )
        verification_summary_records.append(
            _verification_summary(summary)
        )

        daily_counts[date_text] = {
            "forecast": 1 if bp_available else 0,
            "calibration": 0,
            "nap": len(nap_details) or (1 if sleep.get("nap_time_range") else 0),
            "sleep_tracking": 1 if _good_status(sleep) else 0,
            "sleep_apnea": 1 if _good_status(sleep_apnea) else 0,
            "sleep_detail": (
                1 if sleep.get("detail_status") == "Extracted" else 0
            ),
            "hrv": 1 if _good_status(hrv) else 0,
            "activity": 1 if _good_status(activity) else 0,
        }

    return {
        "all_sleep_records": all_sleep_records,
        "all_hrv_records": all_hrv_records,
        "all_activity_records": all_activity_records,
        "all_bp_records": all_bp_records,
        "all_workout_summary_records": all_workout_summary_records,
        "all_workout_detail_records": all_workout_detail_records,
        "all_nap_detail_records": all_nap_detail_records,
        "all_body_energy_records": all_body_energy_records,
        "all_insight_all_records": all_insight_all_records,
        "verification_summary_records": verification_summary_records,
        "daily_counts": daily_counts,
    }


def filter_metrics_verification_records(records):
    """Keep only comparisons supported by actual Metrics summary values.

    The old Data Verification engine contains comparisons for fields that used
    to be exposed after expanding every Insight card.  The new requirement says
    summary must be scanned only, so unsupported one-sided comparisons must not
    be reported as extraction failures.
    """
    kept = []

    for record in records or []:
        if record.get("insight_field") in COMPARABLE_SUMMARY_FIELDS:
            kept.append(record)

    return kept
