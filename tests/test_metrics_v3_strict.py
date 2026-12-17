from datetime import date
import json

from circul.driver import create_driver
from circul.calendar_utils import open_calendar, select_date
from circul.metrics_navigation import open_metrics
from circul.metrics_v2 import extract_metrics_v2_current_date
from selenium.webdriver.support.ui import WebDriverWait

TARGET_DATE = date(2026, 10, 10)


def _nonempty_count(record):
    if not isinstance(record, dict):
        return 0
    ignored = {
        "date", "status", "detail_status", "source", "page_title",
        "observed_fields", "structure_observed", "detail_rows",
    }
    return sum(
        1 for key, value in record.items()
        if key not in ignored and value not in {None, "", "--", [], {}}
    )


def main():
    print("Connecting to Appium...")
    driver = create_driver()
    print("Connected!")

    try:
        open_metrics(driver)
        wait = WebDriverWait(driver, 10)

        print(f"Selecting Metrics test date: {TARGET_DATE.isoformat()}")
        open_calendar(driver, wait)
        select_date(driver, wait, TARGET_DATE)

        result = extract_metrics_v2_current_date(driver, TARGET_DATE)

        output_path = f"metrics_v3_strict_test_{TARGET_DATE.isoformat()}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        print("\n" + "=" * 70)
        print("METRICS V3 STRICT TEST FINISHED")
        print("=" * 70)
        print(f"Saved: {output_path}")

        print("\nSummary modules:")
        for module, status in result["summary_status"].items():
            print(f"  {module}: {status}")

        print("\nDetail modules (ACTUAL parser status):")
        for module, status in result["detail_status"].items():
            record = result["details"].get(module) or {}
            source = record.get("source")
            page_title = record.get("page_title")
            count = _nonempty_count(record)
            print(
                f"  {module}: {status} | values={count} | "
                f"source={source!r} | page={page_title!r}"
            )

        # Hard assertions prevent a false green test.
        sleep = result["details"].get("sleep") or {}
        assert sleep.get("source") == "Metrics > Sleep module", sleep
        assert sleep.get("page_title") == "Detail Sleep Information", sleep

        hrv = result["details"].get("hrv") or {}
        assert hrv.get("source") == "Metrics > HRV module", hrv
        assert hrv.get("page_title") in {"HRV", "Detail HRV Information"}, hrv

        activity = result["details"].get("activity") or {}
        assert activity.get("source") == "Metrics > Activity module", activity
        assert activity.get("page_title") == "Activity", activity

        print("\nSTRICT ROUTE ASSERTIONS: PASS")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
