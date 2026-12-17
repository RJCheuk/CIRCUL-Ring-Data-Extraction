#!/usr/bin/env python3
"""
Standalone Abnormal Values test V2.

This script DOES NOT run Appium and DOES NOT modify production data.
It imports the production detector from circul.abnormal_values and injects
synthetic BP/Sleep records to verify the four current rules:

1) Average Sleep HR >= 90 bpm
2) SBP >= 140 mmHg
3) DBP >= 90 mmHg
4) Average Sleep SpO2 <= 95%

IMPORTANT:
The production detector sorts output by:
    date -> measurement_time -> variable

Therefore this test verifies the SET OF EXPECTED ALERTS, not list order.

Run from CIRCUL_Modular_v11:
    python test_abnormal_values.py

Output:
    abnormal_values_test_result.json
"""

from __future__ import annotations

import json
from pathlib import Path

from circul.abnormal_values import build_abnormal_value_records


def signature(record):
    return (
        str(record.get("measurement_time") or ""),
        str(record.get("variable") or ""),
        record.get("value"),
        str(record.get("unit") or ""),
    )


def main():
    bp_records = [
        {
            "date": "2026-10-10",
            "type": "BP Forecast",
            "time": "08:00",
            "sbp": 139,
            "dbp": 89,
        },
        {
            "date": "2026-10-10",
            "type": "BP Forecast",
            "time": "09:00",
            "sbp": 140,
            "dbp": 90,
        },
        {
            "date": "2026-10-10",
            "type": "BP Forecast",
            "time": "10:00",
            "sbp": "146 mmHg",
            "dbp": "95",
        },
    ]

    sleep_records = [
        {
            "date": "2026-10-10",
            "type": "Sleep Tracking",
            "time": "05:59",
            "hr_avg": 89,
            "avg_spo2": 96,
        },
        {
            "date": "2026-10-10",
            "type": "Sleep Tracking",
            "time": "06:30",
            "hr_avg": "90 bpm",
            "avg_spo2": "95%",
        },
        {
            "date": "2026-10-10",
            "type": "Sleep Tracking",
            "time": "07:00",
            "hr_avg": 92,
            "avg_spo2": "--",
        },
        {
            "date": "2026-10-10",
            "type": "Sleep Apnea",
            "time": "07:30",
            "hr_avg": 99,
            "avg_spo2": 90,
        },
    ]

    records = build_abnormal_value_records(
        all_bp_records=bp_records,
        all_sleep_records=sleep_records,
    )

    print("=" * 70)
    print("ABNORMAL VALUES UNIT / BOUNDARY TEST V2")
    print("=" * 70)

    for index, record in enumerate(records, start=1):
        print(
            f"{index}. "
            f"{record.get('measurement_time')} | "
            f"{record.get('variable')}: "
            f"{record.get('value')} {record.get('unit')} "
            f"(threshold {record.get('threshold')})"
        )

    actual = {
        signature(record)
        for record in records
    }

    expected = {
        ("06:30", "Average Sleep Heart Rate", 90, "bpm"),
        ("06:30", "Average Sleep SpO2", 95, "%"),
        ("07:00", "Average Sleep Heart Rate", 92, "bpm"),
        ("09:00", "Systolic Blood Pressure", 140, "mmHg"),
        ("09:00", "Diastolic Blood Pressure", 90, "mmHg"),
        ("10:00", "Systolic Blood Pressure", 146, "mmHg"),
        ("10:00", "Diastolic Blood Pressure", 95, "mmHg"),
    }

    missing = expected - actual
    unexpected = actual - expected

    assert len(records) == 7, (
        f"Expected exactly 7 abnormal rows, got {len(records)}."
    )

    assert not missing, (
        "Expected alerts were missing:\n"
        + "\n".join(map(str, sorted(missing)))
    )

    assert not unexpected, (
        "Unexpected alerts were produced:\n"
        + "\n".join(map(str, sorted(unexpected)))
    )

    assert not any(
        record.get("measurement_time") == "08:00"
        for record in records
    ), "Normal BP 139/89 was incorrectly flagged."

    assert not any(
        record.get("measurement_time") == "05:59"
        for record in records
    ), "Normal Sleep HR 89 / SpO2 96 was incorrectly flagged."

    assert not any(
        record.get("measurement_time") == "07:30"
        for record in records
    ), "Sleep Apnea overlap was incorrectly flagged."

    seven_am = [
        record
        for record in records
        if record.get("measurement_time") == "07:00"
    ]

    assert len(seven_am) == 1, (
        "07:00 missing-SpO2 case should produce exactly one alert."
    )

    assert seven_am[0].get("variable") == "Average Sleep Heart Rate", (
        "07:00 missing-SpO2 case produced the wrong alert."
    )

    output = Path("abnormal_values_test_result.json")
    output.write_text(
        json.dumps(records, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print()
    print("PASS")
    print("- BP 139/89: no alert")
    print("- BP 140/90: exact-boundary SBP + DBP alerts")
    print("- BP 146/95: SBP + DBP alerts")
    print("- Sleep HR 89 / SpO2 96: no alert")
    print("- Sleep HR 90 / SpO2 95: exact-boundary HR + SpO2 alerts")
    print("- Missing SpO2: ignored; HR alert remains")
    print("- Sleep Apnea overlap: ignored")
    print("- Output ordering is intentionally NOT part of the test")
    print()
    print(f"Saved: {output.resolve()}")


if __name__ == "__main__":
    main()
