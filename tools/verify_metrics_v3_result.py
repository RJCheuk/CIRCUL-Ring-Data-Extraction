import json
from pathlib import Path

DEFAULT_FILE = Path("metrics_v3_strict_test_2026-10-10.json")


def _is_empty_value(value):
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in {"", "--"}
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _nonempty_count(record):
    if not isinstance(record, dict):
        return 0
    ignored = {
        "date",
        "status",
        "detail_status",
        "source",
        "page_title",
        "observed_fields",
        "structure_observed",
        "detail_rows",
    }
    return sum(
        1
        for key, value in record.items()
        if key not in ignored and not _is_empty_value(value)
    )


def main(path=DEFAULT_FILE):
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        result = json.load(f)

    print(f"Verifying existing result: {path}")

    for module, status in result["detail_status"].items():
        record = result["details"].get(module) or {}
        print(
            f"{module}: {status} | values={_nonempty_count(record)} | "
            f"source={record.get('source')!r} | "
            f"page={record.get('page_title')!r}"
        )

    sleep = result["details"].get("sleep") or {}
    assert sleep.get("source") == "Metrics > Sleep module", sleep
    assert sleep.get("page_title") == "Detail Sleep Information", sleep
    assert sleep.get("status") == "Extracted", sleep

    activity = result["details"].get("activity") or {}
    assert activity.get("source") == "Metrics > Activity module", activity
    assert activity.get("page_title") == "Activity", activity
    assert activity.get("status") == "Extracted", activity

    body_energy = result["details"].get("body_energy") or {}
    assert body_energy.get("source") == (
        "Metrics > Body Energy > More (legacy inline-row parser)"
    ), body_energy
    assert body_energy.get("status") == "Extracted", body_energy

    hrv = result["details"].get("hrv") or {}
    assert hrv.get("source") == "Metrics > HRV module", hrv
    assert hrv.get("page_title") in {"HRV", "Detail HRV Information"}, hrv
    assert hrv.get("status") == "Extracted", hrv

    sleep_apnea = result["details"].get("sleep_apnea") or {}
    assert sleep_apnea.get("status") in {"Extracted", "No Data"}, sleep_apnea

    print("\nSTRICT ROUTE ASSERTIONS: PASS")


if __name__ == "__main__":
    main()
