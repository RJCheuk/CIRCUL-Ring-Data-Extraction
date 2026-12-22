"""Regression tests for Metrics detail fields copied into Insight-All."""

from circul.metrics_adapter import _metrics_snapshot, adapt_metrics_batch


def test_sleep_detail_fills_missing_insight_fields():
    summary = {
        "sleep_avg_hr": None,
        "sleep_asleep_time": None,
        "sleep_nap_1": None,
    }
    details = {
        "sleep": {
            "awake_duration": "44min",
            "rem_duration": "1h1min",
            "time_asleep": "6h39min",
            "hr_avg": 60,
            "nap_time_range": "12:04-13:10",
        }
    }

    snapshot = _metrics_snapshot(summary, details)

    assert snapshot["sleep_awake_time"] == "44min"
    assert snapshot["sleep_rem_time"] == "1h1min"
    assert snapshot["sleep_asleep_time"] == "6h39min"
    assert snapshot["sleep_avg_hr"] == 60
    assert snapshot["sleep_nap_1"] == "12:04-13:10"


def test_summary_values_are_not_overwritten_by_detail_values():
    summary = {
        "sleep_avg_hr": 59,
        "activity_duration": "20min/3h0min",
    }
    details = {
        "sleep": {"hr_avg": 60},
        "activity": {"activity_time": "20min"},
    }

    snapshot = _metrics_snapshot(summary, details)

    assert snapshot["sleep_avg_hr"] == 59
    assert snapshot["activity_duration"] == "20min/3h0min"


def test_hrv_summary_values_are_not_overwritten_by_detail_values():
    snapshot = _metrics_snapshot(
        {
            "hrv_sdnn": 64.7,
            "hrv_hf_lf": 1.9,
            "hrv_rmssd_change": "+1.0ms",
        },
        {
            "hrv": {
                "sdnn": 31.9,
                "lf_hf": 0.5,
                "source": "Metrics > HRV module",
            }
        },
    )

    assert snapshot["hrv_sdnn"] == 64.7
    assert snapshot["hrv_hf_lf"] == 1.9
    assert snapshot["hrv_summary_source"] == "Metrics summary card"
    assert snapshot["hrv_detail_source"] == "Metrics > HRV module"


def test_activity_progress_is_not_fabricated_from_raw_detail():
    snapshot = _metrics_snapshot(
        {},
        {"activity": {"activity_time": "20min", "total_steps": 2734}},
    )

    assert snapshot["activity_duration"] == "20min"
    assert snapshot["activity_steps"] == 2734
    assert snapshot.get("activity_time_progress") is None
    assert snapshot.get("activity_step_progress") is None
    assert snapshot.get("activity_cal_progress") is None
    assert snapshot.get("activity_resting_cal") is None


def test_adapter_routes_bp_workout_nap_and_hrv_sources():
    adapted = adapt_metrics_batch([
        {
            "date": "2026-10-10",
            "summary": {
                "sleep_hrv": "42.7ms",
                "hrv_rmssd_change": "+1.0ms",
                "bp_forecast_sbp": "120",
                "bp_forecast_dbp": "80",
            },
            "details": {
                "sleep": {},
                "activity": {
                    "status": "Extracted",
                    "workout_summaries": [{"workout_index": 1}],
                    "workout_details": [{"status": "Extracted"}],
                },
                "hrv": {
                    "status": "Extracted",
                    "source": "Metrics > HRV module",
                    "sdnn": 64.7,
                },
                "bp_forecast": {
                    "status": "Extracted",
                    "source": "Metrics > BP Forecasts inline card",
                    "bp_forecast_measurement_time": "21:02",
                    "bp_forecast_sbp": "120",
                    "bp_forecast_dbp": "80",
                },
            },
            "nap_details": [{"status": "Extracted"}],
        }
    ])

    assert adapted["all_bp_records"][0]["sbp"] == "120"
    assert adapted["all_workout_summary_records"][0]["workout_index"] == 1
    assert adapted["all_workout_detail_records"][0]["status"] == "Extracted"
    assert adapted["all_nap_detail_records"][0]["status"] == "Extracted"
    snapshot = adapted["all_insight_all_records"][0]
    assert snapshot["hrv_summary_source"] == "Metrics summary card"
    assert snapshot["hrv_detail_source"] == "Metrics > HRV module"


if __name__ == "__main__":
    test_sleep_detail_fills_missing_insight_fields()
    test_summary_values_are_not_overwritten_by_detail_values()
    test_activity_progress_is_not_fabricated_from_raw_detail()
    test_adapter_routes_bp_workout_nap_and_hrv_sources()
    print("METRICS ADAPTER SNAPSHOT TESTS: PASS")
