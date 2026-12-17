"""Top-level extraction workflow.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import time
from selenium.webdriver.support.ui import WebDriverWait

from .activity import build_activity_error_records, extract_all_activity_records
from .abnormal_values import build_abnormal_value_records, print_abnormal_value_summary
from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .daily_flow import count_day_records, deduplicate_bp_records, deduplicate_sleep_records, extract_all_daily_records, print_day_results
from .daily_flow_summary import extract_all_daily_flow_summary_records
from .data_verification import build_data_verification_records
from .driver import create_driver
from .excel_export import export_to_excel
from .hrv import build_hrv_error_records, extract_all_hrv_records
from .insight import build_body_energy_error_records, build_heart_health_error_records, extract_all_insight_records
from .insight_all import extract_all_insight_all_records
from .navigation import open_daily_flow
from .nap import extract_all_nap_detail_records
from .my_metrics import extract_all_my_metrics_records


def main():
    driver = None

    all_bp_records = []
    all_sleep_records = []
    all_hrv_records = []
    all_activity_records = []
    all_workout_summary_records = []
    all_workout_detail_records = []
    all_nap_detail_records = []
    all_body_energy_records = []
    all_heart_health_records = []
    all_daily_flow_summary_records = []
    all_my_metrics_records = []
    all_insight_all_records = []
    all_data_verification_records = []
    all_abnormal_value_records = []

    daily_counts = {}

    try:
        driver = create_driver()

        wait = WebDriverWait(
            driver,
            20
        )

        time.sleep(3)

        open_daily_flow(
            driver
        )

        for target_date in date_range(
            START_DATE,
            END_DATE
        ):
            print("\n\n")
            print("#" * 70)

            print(
                f"PROCESSING DATE: "
                f"{target_date.isoformat()}"
            )

            print("#" * 70)

            open_calendar(
                driver,
                wait
            )

            select_date(
                driver,
                wait,
                target_date
            )

            (
                day_bp_records,
                day_sleep_records
            ) = extract_all_daily_records(
                driver,
                target_date
            )

            counts = count_day_records(
                day_bp_records,
                day_sleep_records
            )

            daily_counts[
                target_date.isoformat()
            ] = counts

            all_bp_records.extend(
                day_bp_records
            )

            all_sleep_records.extend(
                day_sleep_records
            )

            print_day_results(
                target_date,
                day_bp_records,
                day_sleep_records
            )

            time.sleep(1)

        all_bp_records = (
            deduplicate_bp_records(
                all_bp_records
            )
        )

        all_sleep_records = (
            deduplicate_sleep_records(
                all_sleep_records
            )
        )

        # ----------------------------------------------------
        # Phase 2: HRV
        # ----------------------------------------------------

        try:
            all_hrv_records = (
                extract_all_hrv_records(
                    driver,
                    wait
                )
            )

        except Exception as hrv_error:
            print("\nHRV PHASE ERROR:")
            print(hrv_error)

            all_hrv_records = (
                build_hrv_error_records(
                    hrv_error
                )
            )

            try:
                driver.save_screenshot(
                    "debug_hrv_phase.png"
                )

                with open(
                    "debug_hrv_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "HRV debug files saved:"
                )
                print(
                    "  debug_hrv_phase.png"
                )
                print(
                    "  debug_hrv_phase.xml"
                )

            except Exception:
                pass

        # Add HRV status to daily summary counts.
        for record in all_hrv_records:
            date_text = record[
                "date"
            ]

            if date_text not in daily_counts:
                daily_counts[
                    date_text
                ] = {
                    "forecast": 0,
                    "calibration": 0,
                    "nap": 0,
                    "sleep_tracking": 0,
                    "sleep_apnea": 0,
                    "sleep_detail": 0,
                    "hrv": 0
                }

            daily_counts[
                date_text
            ][
                "hrv"
            ] = (
                1
                if record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
                else
                0
            )

        # ----------------------------------------------------
        # Phase 3: Activity
        # ----------------------------------------------------

        try:
            (
                all_activity_records,
                all_workout_summary_records,
                all_workout_detail_records
            ) = extract_all_activity_records(
                driver,
                wait
            )

        except Exception as activity_error:
            print("\nACTIVITY PHASE ERROR:")
            print(activity_error)

            all_activity_records = (
                build_activity_error_records(
                    activity_error
                )
            )

            all_workout_summary_records = []
            all_workout_detail_records = []

            try:
                driver.save_screenshot(
                    "debug_activity_phase.png"
                )

                with open(
                    "debug_activity_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "Activity debug files saved:"
                )
                print(
                    "  debug_activity_phase.png"
                )
                print(
                    "  debug_activity_phase.xml"
                )

            except Exception:
                pass

        # Add Activity status to daily counts.
        for record in all_activity_records:
            date_text = record[
                "date"
            ]

            if date_text not in daily_counts:
                daily_counts[
                    date_text
                ] = {
                    "forecast": 0,
                    "calibration": 0,
                    "nap": 0,
                    "sleep_tracking": 0,
                    "sleep_apnea": 0,
                    "sleep_detail": 0,
                    "hrv": 0
                }

            daily_counts[
                date_text
            ][
                "activity"
            ] = (
                1
                if record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
                else
                0
            )


        # ----------------------------------------------------
        # Phase 4: Insight
        # Body Energy + Heart Health Predictions
        # ----------------------------------------------------

        try:
            (
                all_body_energy_records,
                all_heart_health_records
            ) = extract_all_insight_records(
                driver,
                wait
            )

        except Exception as insight_error:
            print("\nINSIGHT PHASE ERROR:")
            print(insight_error)

            all_body_energy_records = (
                build_body_energy_error_records(
                    insight_error
                )
            )

            all_heart_health_records = (
                build_heart_health_error_records(
                    insight_error
                )
            )

            try:
                driver.save_screenshot(
                    "debug_insight_phase.png"
                )

                with open(
                    "debug_insight_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "Insight debug files saved:"
                )

                print(
                    "  debug_insight_phase.png"
                )

                print(
                    "  debug_insight_phase.xml"
                )

            except Exception:
                pass

        # ----------------------------------------------------
        # Phase 5: Insight All
        # Independent all-Insight snapshot for comparison/audit
        # ----------------------------------------------------

        try:
            all_insight_all_records = (
                extract_all_insight_all_records(
                    driver,
                    wait
                )
            )

        except Exception as insight_all_error:
            print("\nINSIGHT ALL PHASE ERROR:")
            print(insight_all_error)
            all_insight_all_records = []

            try:
                driver.save_screenshot(
                    "debug_insight_all_phase.png"
                )

                with open(
                    "debug_insight_all_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

            except Exception:
                pass

        # ----------------------------------------------------
        # Phase 5b: Data Verification
        # Compare stable/original extraction vs Insight All
        # ----------------------------------------------------

        try:
            all_data_verification_records = (
                build_data_verification_records(
                    all_bp_records=all_bp_records,
                    all_sleep_records=all_sleep_records,
                    all_hrv_records=all_hrv_records,
                    all_activity_records=all_activity_records,
                    all_body_energy_records=all_body_energy_records,
                    all_heart_health_records=all_heart_health_records,
                    all_insight_all_records=all_insight_all_records,
                )
            )

        except Exception as verification_error:
            print("\nDATA VERIFICATION PHASE ERROR:")
            print(verification_error)
            all_data_verification_records = []

        # ----------------------------------------------------
        # Phase 5c: Abnormal Values
        # Evaluate already-extracted BP + Sleep Detail values.
        # This is downstream-only and does not alter extraction.
        # ----------------------------------------------------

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

        except Exception as abnormal_values_error:
            print("\nABNORMAL VALUES PHASE ERROR:")
            print(abnormal_values_error)
            all_abnormal_value_records = []

        # ----------------------------------------------------
        # Phase 6: Nap Detail
        # Insight -> Sleep -> Naps
        # ----------------------------------------------------

        try:
            all_nap_detail_records = (
                extract_all_nap_detail_records(
                    driver,
                    wait
                )
            )

        except Exception as nap_error:
            print("\nNAP DETAIL PHASE ERROR:")
            print(nap_error)
            all_nap_detail_records = []

            try:
                driver.save_screenshot(
                    "debug_nap_detail_phase.png"
                )

                with open(
                    "debug_nap_detail_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

            except Exception:
                pass

        # ----------------------------------------------------
        # Phase 7: Daily Flow Summary
        # Summary cards only; no detail-card clicks
        # ----------------------------------------------------

        try:
            all_daily_flow_summary_records = (
                extract_all_daily_flow_summary_records(
                    driver,
                    wait
                )
            )

        except Exception as daily_flow_summary_error:
            print("\nDAILY FLOW SUMMARY PHASE ERROR:")
            print(daily_flow_summary_error)
            all_daily_flow_summary_records = []

            try:
                driver.save_screenshot(
                    "debug_daily_flow_summary_phase.png"
                )

                with open(
                    "debug_daily_flow_summary_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

            except Exception:
                pass

        # ----------------------------------------------------
        # Phase 8: My Metrics
        # Home -> My Metrics -> More -> Metrics
        # ----------------------------------------------------

        try:
            all_my_metrics_records = (
                extract_all_my_metrics_records(
                    driver,
                    wait
                )
            )

        except Exception as my_metrics_error:
            print("\nMY METRICS PHASE ERROR:")
            print(my_metrics_error)
            all_my_metrics_records = []

            try:
                driver.save_screenshot(
                    "debug_my_metrics_phase.png"
                )

                with open(
                    "debug_my_metrics_phase.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

            except Exception:
                pass

        total_body_energy_records = sum(
            1
            for record in all_body_energy_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_heart_health_records = sum(
            1
            for record in all_heart_health_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_forecasts = sum(
            1
            for record in all_bp_records
            if (
                record["type"]
                == "BP Forecast"
            )
        )

        total_naps = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "nap"
            )
        )

        total_sleep_tracking = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "sleep tracking"
            )
        )

        total_sleep_apnea = sum(
            1
            for record in all_sleep_records
            if (
                record["type"].lower()
                == "sleep apnea"
            )
        )

        total_sleep_details = sum(
            1
            for record in all_sleep_records
            if (
                record.get(
                    "detail_status"
                )
                == "Extracted"
            )
        )

        total_hrv_records = sum(
            1
            for record in all_hrv_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_activity_records = sum(
            1
            for record in all_activity_records
            if (
                record.get(
                    "status"
                )
                in {
                    "Extracted",
                    "Partial"
                }
            )
        )

        total_workout_records = len(
            all_workout_summary_records
        )

        total_workout_details = sum(
            1
            for record in all_workout_detail_records
            if record.get(
                "status"
            ) in {
                "Extracted",
                "Partial"
            }
        )

        total_nap_details = sum(
            1
            for record in all_nap_detail_records
            if record.get(
                "status"
            ) in {
                "Extracted",
                "Partial"
            }
        )

        print("\n")
        print("=" * 70)
        print(
            "BATCH EXTRACTION COMPLETE"
        )
        print("=" * 70)

        print(
            f"Date range: "
            f"{START_DATE.isoformat()} "
            f"to "
            f"{END_DATE.isoformat()}"
        )

        print(
            f"Total BP Forecasts: "
            f"{total_forecasts}"
        )

        print(
            f"Total Naps: "
            f"{total_naps}"
        )

        print(
            f"Total Sleep Tracking records: "
            f"{total_sleep_tracking}"
        )

        print(
            f"Total Sleep Apnea records: "
            f"{total_sleep_apnea}"
        )

        print(
            f"Total Sleep Details extracted: "
            f"{total_sleep_details}"
        )

        print(
            f"Total HRV records extracted: "
            f"{total_hrv_records}"
        )

        print(
            f"Total Activity records extracted: "
            f"{total_activity_records}"
        )

        print(
            f"Total Workout records found: "
            f"{total_workout_records}"
        )

        print(
            f"Total Workout details extracted: "
            f"{total_workout_details}"
        )

        print(
            f"Total Nap details extracted: "
            f"{total_nap_details}"
        )

        print(
            f"Total Body Energy records extracted: "
            f"{total_body_energy_records}"
        )

        print(
            f"Total Heart Health records extracted: "
            f"{total_heart_health_records}"
        )

        print(
            f"Total My Metrics rows extracted: "
            f"{len(all_my_metrics_records)}"
        )

        print(
            f"Total Insight All rows extracted: "
            f"{len(all_insight_all_records)}"
        )

        export_to_excel(
            all_bp_records,
            all_sleep_records,
            all_hrv_records,
            all_activity_records,
            all_workout_summary_records,
            all_workout_detail_records,
            all_nap_detail_records,
            all_body_energy_records,
            all_heart_health_records,
            all_daily_flow_summary_records,
            all_my_metrics_records,
            daily_counts,
            all_insight_all_records=all_insight_all_records,
            all_data_verification_records=all_data_verification_records,
            all_abnormal_value_records=all_abnormal_value_records
        )

        print(
            "\nExtraction and Excel export are complete."
        )

    except Exception as error:
        print("\nERROR:")
        print(error)

        if driver is not None:
            try:
                driver.save_screenshot(
                    "debug_batch_data.png"
                )

                with open(
                    "debug_batch_data.xml",
                    "w",
                    encoding="utf-8"
                ) as file:
                    file.write(
                        driver.page_source
                    )

                print(
                    "\nDebug files saved:"
                )
                print(
                    "  debug_batch_data.png"
                )
                print(
                    "  debug_batch_data.xml"
                )

            except Exception:
                pass

    finally:
        if driver is not None:
            try:
                driver.quit()

                print(
                    "\nAppium session closed."
                )

            except Exception as quit_error:
                # The Appium session may already have expired or
                # terminated. At this point extraction/export has
                # already completed, so this is only a cleanup issue.
                print(
                    "\nAppium session was already closed "
                    "or could not be closed cleanly."
                )

                print(
                    "Cleanup message:",
                    type(quit_error).__name__
                )
