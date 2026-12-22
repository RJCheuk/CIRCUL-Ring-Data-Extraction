"""Metrics-only production workflow for the Dec-2026 CIRCUL UI.

Production requirement:
    Metrics summary + module detail for Sleep, Activity, Body Energy, HRV,
    Sleep Apnea, BP Forecasts, Workout, and Nap.

    Legacy Daily Flow / Home navigation remains in the repository for
    reference. Nap is now entered from the Metrics Sleep summary card.
"""

import time
from selenium.webdriver.support.ui import WebDriverWait

from .abnormal_values import (
    build_abnormal_value_records,
    print_abnormal_value_summary,
)
from .config import END_DATE, START_DATE
from .data_verification import (
    build_data_verification_records,
    print_verification_summary,
)
from .driver import create_driver
from .excel_export import export_to_excel
from .metrics_adapter import (
    adapt_metrics_batch,
    filter_metrics_verification_records,
)
from .metrics_v2 import extract_all_metrics_v2_records


def _count_good(records):
    return sum(
        1
        for record in records or []
        if str(record.get("status") or "").strip()
        in {"Extracted", "Partial"}
    )


def main():
    driver = None

    try:
        driver = create_driver()
        wait = WebDriverWait(driver, 20)
        time.sleep(3)

        print("\n" + "#" * 70)
        print("STARTING METRICS-ONLY PRODUCTION EXTRACTION")
        print("#" * 70)
        print(
            f"Date range: {START_DATE.isoformat()} "
            f"to {END_DATE.isoformat()}"
        )

        metrics_records = extract_all_metrics_v2_records(
            driver,
            wait,
        )

        adapted = adapt_metrics_batch(metrics_records)

        all_sleep_records = adapted["all_sleep_records"]
        all_bp_records = adapted["all_bp_records"]
        all_hrv_records = adapted["all_hrv_records"]
        all_activity_records = adapted["all_activity_records"]
        all_workout_summary_records = adapted[
            "all_workout_summary_records"
        ]
        all_workout_detail_records = adapted[
            "all_workout_detail_records"
        ]
        all_nap_detail_records = adapted[
            "all_nap_detail_records"
        ]
        all_body_energy_records = adapted["all_body_energy_records"]
        all_insight_all_records = adapted["all_insight_all_records"]
        verification_summary_records = adapted[
            "verification_summary_records"
        ]
        daily_counts = adapted["daily_counts"]

        # ----------------------------------------------------
        # Data Verification
        # ----------------------------------------------------
        # Reuse the existing comparison engine, but only keep pairs whose
        # summary-side value is actually exposed by the new "summary scan only"
        # requirement.  This avoids false ORIGINAL_ONLY discrepancies.
        try:
            verification_records = build_data_verification_records(
                all_bp_records=all_bp_records,
                all_sleep_records=all_sleep_records,
                all_hrv_records=all_hrv_records,
                all_activity_records=all_activity_records,
                all_body_energy_records=all_body_energy_records,
                all_heart_health_records=[],
                all_insight_all_records=verification_summary_records,
            )
            all_data_verification_records = (
                filter_metrics_verification_records(
                    verification_records
                )
            )
            print_verification_summary(
                all_data_verification_records
            )
        except Exception as error:
            print("\nDATA VERIFICATION PHASE ERROR:")
            print(error)
            all_data_verification_records = []

        # ----------------------------------------------------
        # Abnormal Values
        # ----------------------------------------------------
        # BP is outside the current five-module Metrics requirement, so this
        # phase currently evaluates the validated Sleep thresholds only:
        # Avg Sleep HR >= 90 and Avg Sleep SpO2 <= 95.
        try:
            all_abnormal_value_records = (
                build_abnormal_value_records(
                    all_bp_records=all_bp_records,
                    all_sleep_records=all_sleep_records,
                )
            )
            print_abnormal_value_summary(
                all_abnormal_value_records
            )
        except Exception as error:
            print("\nABNORMAL VALUES PHASE ERROR:")
            print(error)
            all_abnormal_value_records = []

        # ----------------------------------------------------
        # Existing Excel exporter compatibility
        # ----------------------------------------------------
        # Empty legacy collections are intentional.  Keeping the exporter
        # unchanged preserves the existing workbook formatting, Converted
        # worksheet, Data Verification sheet, Abnormal Values behavior and
        # downstream Power Automate expectations.
        export_to_excel(
            all_bp_records,
            all_sleep_records,
            all_hrv_records,
            all_activity_records,
            all_workout_summary_records,
            all_workout_detail_records,
            all_nap_detail_records,
            all_body_energy_records,
            [],                         # heart health
            [],                         # daily flow summary
            [],                         # old My Metrics
            daily_counts,
            all_insight_all_records=all_insight_all_records,
            all_data_verification_records=all_data_verification_records,
            all_abnormal_value_records=all_abnormal_value_records,
        )

        print("\n" + "=" * 70)
        print("METRICS-ONLY PRODUCTION EXTRACTION COMPLETE")
        print("=" * 70)
        print(f"Dates processed: {len(metrics_records)}")
        print(
            "Sleep detail extracted: "
            f"{sum(1 for r in all_sleep_records if r.get('type') == 'Sleep tracking' and r.get('detail_status') == 'Extracted')}"
        )
        print(
            "Activity detail extracted: "
            f"{_count_good(all_activity_records)}"
        )
        print(
            "BP Forecast records extracted: "
            f"{len(all_bp_records)}"
        )
        print(
            "Workout detail extracted: "
            f"{_count_good(all_workout_detail_records)}"
        )
        print(
            "Nap detail extracted: "
            f"{_count_good(all_nap_detail_records)}"
        )
        print(
            "Body Energy detail extracted: "
            f"{_count_good(all_body_energy_records)}"
        )
        print(
            "HRV detail extracted: "
            f"{_count_good(all_hrv_records)}"
        )
        print(
            "Abnormal Values detected: "
            f"{len(all_abnormal_value_records)}"
        )
        print(
            "Data Verification comparisons retained: "
            f"{len(all_data_verification_records)}"
        )
        print("\nExtraction and Excel export are complete.")

    except Exception as error:
        print("\nERROR:")
        print(error)

        if driver is not None:
            try:
                driver.save_screenshot(
                    "debug_metrics_production.png"
                )
                with open(
                    "debug_metrics_production.xml",
                    "w",
                    encoding="utf-8",
                ) as file:
                    file.write(driver.page_source)

                print("\nDebug files saved:")
                print("  debug_metrics_production.png")
                print("  debug_metrics_production.xml")
            except Exception:
                pass

        raise

    finally:
        if driver is not None:
            try:
                driver.quit()
                print("\nAppium session closed.")
            except Exception as quit_error:
                print(
                    "\nAppium session was already closed "
                    "or could not be closed cleanly."
                )
                print(
                    "Cleanup message:",
                    type(quit_error).__name__,
                )
