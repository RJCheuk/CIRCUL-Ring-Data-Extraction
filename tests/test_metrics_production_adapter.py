"""No-Appium smoke test for the Metrics V3 production adapter."""

import json
import sys

from circul.metrics_adapter import adapt_metrics_batch


def main(path):
    with open(path, "r", encoding="utf-8") as file:
        result = json.load(file)

    adapted = adapt_metrics_batch([result])

    sleep = [
        r for r in adapted["all_sleep_records"]
        if r.get("type") == "Sleep tracking"
    ][0]
    apnea = [
        r for r in adapted["all_sleep_records"]
        if r.get("type") == "Sleep Apnea"
    ][0]
    hrv = adapted["all_hrv_records"][0]
    activity = adapted["all_activity_records"][0]
    body = adapted["all_body_energy_records"][0]
    snapshot = adapted["all_insight_all_records"][0]

    assert sleep["detail_status"] == "Extracted"
    assert sleep["hr_avg"] == 60
    assert hrv["rmssd"] == 42.7
    assert activity["total_steps"] == "2734"
    assert body["maximum"] == "87.4"
    assert body["body_energy"] == "37.1"
    assert apnea["status"] == "No Data"
    assert snapshot["body_energy_maximum"] == "87.4"
    assert snapshot["hrv_rmssd"] == 42.7

    print("METRICS PRODUCTION ADAPTER SMOKE TEST: PASS")
    print("Sleep:", sleep["detail_status"], "HR avg=", sleep["hr_avg"])
    print("Activity steps:", activity["total_steps"])
    print("Body Energy maximum:", body["maximum"])
    print("HRV RMSSD:", hrv["rmssd"])
    print("Sleep Apnea:", apnea["status"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: python test_metrics_production_adapter.py "
            "metrics_v3_strict_test_YYYY-MM-DD.json"
        )
    main(sys.argv[1])
