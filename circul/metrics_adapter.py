"""Adapters from the validated Metrics V3 result to the existing v11 outputs.

The Dec-2026 production requirement is Metrics-only:
    Metrics summary + Sleep / Activity / Body Energy / HRV / Sleep Apnea detail.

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
}


def _copy_record(value):
    return copy.deepcopy(value) if isinstance(value, dict) else {}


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

    # Keep the standalone HRV detail visible in the same snapshot worksheet.
    hrv = _copy_record(details.get("hrv"))
    snapshot.update({
        "hrv_sdnn": hrv.get("sdnn"),
        "hrv_sdann": hrv.get("sdann"),
        "hrv_rmssd": hrv.get("rmssd"),
        "hrv_hfp": hrv.get("hfp"),
        "hrv_lfp": hrv.get("lfp"),
        "hrv_hf_lf": hrv.get("lf_hf"),
    })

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
    all_body_energy_records = []
    all_insight_all_records = []
    verification_summary_records = []
    daily_counts = {}

    for day in metrics_records or []:
        date_text = day.get("date")
        summary = _copy_record(day.get("summary"))
        details = day.get("details") or {}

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
            all_activity_records.append(activity)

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
            "forecast": 0,
            "calibration": 0,
            "nap": 1 if sleep.get("nap_time_range") else 0,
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
