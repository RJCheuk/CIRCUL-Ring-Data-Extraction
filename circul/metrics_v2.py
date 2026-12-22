"""December-2026 Metrics-only extraction bridge.

Goal
----
Reuse the already-validated CIRCUL detail parsers while replacing only the
navigation layer affected by the UI redesign.

The new Metrics feed still exposes the old ``insight_rv`` card hierarchy and
many old summary resource IDs.  Summary parsing therefore reuses the existing
``insight_all`` card readers.  ``More`` now opens dedicated child detail pages;
those pages are handed to existing parsers where the detail layout is unchanged. The redesigned HRV module has a new compact detail layout and is parsed separately.

This module is intentionally additive and writes no Excel by itself.  It also
keeps the child-page results for Workout and Nap so the adapter can route them
to the existing Excel exporter without reopening the obsolete Daily Flow
workflow.
"""

from __future__ import annotations

import time
from datetime import date

from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait

from .calendar_utils import date_range, open_calendar, select_date
from .config import START_DATE, END_DATE
from .metrics_navigation import (
    open_metrics,
    open_metrics_module_detail,
    open_metrics_module_card_detail,
    open_metrics_submetric_detail,
    expand_metrics_module,
    return_to_metrics,
    scroll_metrics_to_top,
)
from .sleep import extract_sleep_detail
from .activity import extract_activity_current_date
from .hrv import extract_hrv_current_date
from .nap import extract_naps_current_date
from .workout import extract_workouts_current_date
from . import insight_all as legacy_cards


SUMMARY_MODULES = (
    "sleep",
    "activity",
    "body_energy",
    "hrv",
    "sleep_apnea",
    "bp_forecast",
)
DETAIL_MODULES = SUMMARY_MODULES

_SUMMARY_EXTRACTORS = {
    "sleep": legacy_cards.extract_sleep_card,
    "activity": legacy_cards.extract_activity_card,
    "body_energy": legacy_cards.extract_body_energy_card,
    "hrv": legacy_cards.extract_hrv_card,
    "sleep_apnea": legacy_cards.extract_sleep_apnea_card,
    "bp_forecast": legacy_cards.extract_bp_forecast_card,
}


def _empty_summary_record(target_date):
    record = {field: None for field in legacy_cards.INSIGHT_ALL_FIELDS}
    record["date"] = target_date.isoformat()
    return record


def extract_metrics_summary_current_date(driver, target_date):
    """Read the summary values shown directly on the new Metrics cards."""
    open_metrics(driver)
    scroll_metrics_to_top(driver)

    record = _empty_summary_record(target_date)
    found = []
    module_status = {}

    for module in SUMMARY_MODULES:
        try:
            extracted_audit = _SUMMARY_EXTRACTORS[module](driver, record)
            if not extracted_audit.get("found"):
                module_status[module] = "Not present"
                continue

            found.append(module)
            module_status[module] = (
                "Summary and expanded rows extracted"
                if extracted_audit.get("expanded")
                else "Summary extracted"
            )

        except Exception as error:
            module_status[module] = f"Summary failed: {type(error).__name__}"

        finally:
            # Re-establish a deterministic Metrics state before the next card.
            try:
                open_metrics(driver)
            except Exception:
                pass

    record["cards_found"] = ", ".join(found) or None
    record["status"] = "Extracted" if found else "No Data"

    return {
        "record": record,
        "module_status": module_status,
    }


def _optional_text(driver, short_id):
    full = short_id if short_id.startswith("com.") else f"com.circul.zg29:id/{short_id}"
    elements = driver.find_elements(AppiumBy.ID, full)
    for element in elements:
        try:
            text = str(element.text or "").strip()
            if text:
                return text
        except Exception:
            continue
    return None


def _collect_slide_pairs(driver):
    """Collect generic label/value rows if the detail page exposes them."""
    titles = driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/insight_slide_title")
    values = driver.find_elements(AppiumBy.ID, "com.circul.zg29:id/insight_slide_value")
    result = {}
    for index, title in enumerate(titles):
        try:
            label = str(title.text or "").strip()
        except Exception:
            label = ""
        if not label:
            continue
        value = None
        if index < len(values):
            try:
                value = str(values[index].text or "").strip() or None
            except Exception:
                value = None
        result[label] = value
    return result


def extract_body_energy_detail_current(driver, target_date):
    """Read stable fields exposed by the dedicated Body Energy detail page.

    The Dec-2026 probe confirms Maximum / Minimum and the chart tooltip nodes.
    Physical/Mental stress are chart-heavy; if a future build exposes textual
    slide rows they are included under ``detail_rows`` rather than guessed.
    """
    result = {
        "date": target_date.isoformat(),
        "maximum": None,
        "minimum": None,
        "chart_value_left": None,
        "chart_value_right": None,
        "chart_time_left": None,
        "chart_time_right": None,
        "detail_rows": {},
        "status": "Pending",
    }

    resource_map = {
        "maximum": "max_energy",
        "minimum": "min_energy",
        "chart_value_left": "home_stress_recover",
        "chart_value_right": "home_stress_restored_value",
        "chart_time_left": "home_stress_time",
        "chart_time_right": "home_stress_restored_text",
    }

    for _ in range(10):
        for field, rid in resource_map.items():
            value = _optional_text(driver, rid)
            if value is not None:
                result[field] = value

        result["detail_rows"].update(_collect_slide_pairs(driver))

        # Try to expose lower stress detail without assuming fixed coordinates.
        scrollables = []
        for class_name in (
            "android.widget.ScrollView",
            "androidx.recyclerview.widget.RecyclerView",
        ):
            for element in driver.find_elements(AppiumBy.CLASS_NAME, class_name):
                try:
                    if element.is_displayed():
                        r = element.rect
                        scrollables.append((r["width"] * r["height"], element))
                except Exception:
                    pass
        if not scrollables:
            break
        scrollables.sort(key=lambda item: item[0], reverse=True)
        container = scrollables[0][1]
        before = driver.page_source
        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {"elementId": container.id, "direction": "down", "percent": 0.45},
            )
        except Exception:
            break
        time.sleep(0.4)
        if driver.page_source == before:
            break

    found = any(
        result[key] not in {None, ""}
        for key in (
            "maximum",
            "minimum",
            "chart_value_left",
            "chart_value_right",
        )
    ) or bool(result["detail_rows"])
    result["status"] = "Extracted" if found else "No Data"
    return result



def extract_hrv_metrics_detail_current(driver, target_date):
    """Extract the Dec-2026 Metrics HRV detail page.

    The new page is not the legacy ``Detail HRV Information`` screen.  It
    exposes Today HRV, a reference-period average, and a comparison sentence
    using stable ``total_*`` resource IDs.  Chart-only values that are not in
    the Android accessibility hierarchy are intentionally left blank rather
    than inferred from pixels.
    """
    result = {
        "date": target_date.isoformat(),
        "today_hrv": None,
        "reference_title": None,
        "reference_hrv": None,
        "comparison_text": None,
        "about_text": None,
        "status": "Pending",
    }

    mapping = {
        "today_hrv": "total_current_value",
        "reference_title": "total_current_pre_value_title",
        "reference_hrv": "total_current_pre_value",
        "comparison_text": "total_detail_bar_sg",
        "about_text": "total_detail_sg_text",
    }
    for field, rid in mapping.items():
        result[field] = _optional_text(driver, rid)

    if result["today_hrv"] or result["reference_hrv"]:
        result["status"] = "Extracted"
    else:
        result["status"] = "No Data"
    return result



def _current_page_title(driver):
    return _optional_text(driver, "bar_start_text")


def extract_generic_metric_detail_current(driver, target_date, expected_label=None):
    """Parse CIRCUL's repeated Day/Week/Month metric detail template.

    Confirmed on the Dec-2026 HRV and Awake time pages.  The same stable
    ``total_*`` resource IDs expose the current value, reference average,
    comparison sentence and explanatory text.  Chart-only pixels are not
    inferred.
    """
    result = {
        "date": target_date.isoformat(),
        "metric": _optional_text(driver, "bar_start_text"),
        "today_title": _optional_text(driver, "total_current_value_title"),
        "today_value": _optional_text(driver, "total_current_value"),
        "reference_title": _optional_text(driver, "total_current_pre_value_title"),
        "reference_value": _optional_text(driver, "total_current_pre_value"),
        "comparison_title": _optional_text(driver, "total_detail_bar_title"),
        "comparison_text": _optional_text(driver, "total_detail_bar_sg"),
        "about_title": _optional_text(driver, "total_detail_sg_title"),
        "about_text": _optional_text(driver, "total_detail_sg_text"),
        "status": "Pending",
    }
    if result["today_value"] or result["reference_value"]:
        result["status"] = "Extracted"
    else:
        result["status"] = "No Data"
    if expected_label:
        result["requested_metric"] = expected_label
    return result



def extract_sleep_module_detail_current(driver, target_date):
    """Metrics -> Sleep MODULE -> Detail Sleep Information -> old parser."""
    open_metrics_module_card_detail(driver, "sleep")
    page_title = _current_page_title(driver)
    if page_title != "Detail Sleep Information":
        raise RuntimeError(
            "Sleep navigation was not verified: expected "
            f"'Detail Sleep Information', got {page_title!r}."
        )

    detail = extract_sleep_detail(driver)
    result = {
        "date": target_date.isoformat(),
        "source": "Metrics > Sleep module",
        "page_title": page_title,
        **detail,
    }
    raw_status = result.get("detail_status")
    result["status"] = (
        "Extracted"
        if raw_status == "Extracted"
        else (raw_status or "No Data")
    )
    return result


def extract_hrv_module_detail_current(driver, target_date):
    """Metrics -> standalone HRV MODULE -> actual HRV child page -> parser."""
    open_metrics_module_card_detail(driver, "hrv")
    page_title = _current_page_title(driver)

    # Legacy full HRV detail page: reuse the original validated parser.
    if _is_legacy_hrv_detail(driver):
        result = extract_hrv_current_date(driver, target_date)
        result["source"] = "Metrics > HRV module"
        result["page_title"] = page_title
        return result

    # Current compact HRV page: parse the repeated Day/Week/Month template.
    if (
        page_title == "HRV"
        and driver.find_elements(
            AppiumBy.ID, "com.circul.zg29:id/total_current_value"
        )
        and driver.find_elements(
            AppiumBy.ID, "com.circul.zg29:id/total_detail_day"
        )
    ):
        result = extract_generic_metric_detail_current(
            driver, target_date, expected_label="HRV"
        )
        result["source"] = "Metrics > HRV module"
        result["page_title"] = page_title
        return result

    raise RuntimeError(
        "Standalone HRV module was clicked, but no recognized HRV detail "
        f"layout was present (title={page_title!r})."
    )


def _expand_sleep_and_collect_rows(driver):
    """Expand Sleep and collect its resource-id-backed row values."""
    open_metrics(driver)
    aliases = legacy_cards.CARD_SPECS["sleep"]["aliases"]
    card_info = legacy_cards._locate_card(driver, aliases)
    if not card_info:
        raise RuntimeError("Sleep card not found on Metrics.")

    if not legacy_cards._expand_located_card(
        driver,
        aliases,
        legacy_cards.SLEEP_DETAIL_ROWS,
    ):
        raise RuntimeError("Could not expand Sleep card on Metrics.")

    record = {}
    audit = legacy_cards._new_audit("sleep")
    legacy_cards._collect_detail_rows(
        driver,
        record,
        audit,
        legacy_cards.SLEEP_DETAIL_ROWS,
        max_scrolls=30,
    )
    return record, audit


def extract_sleep_metrics_details_current(driver, target_date):
    """Extract Sleep's expanded rows and their repeated generic detail pages.

    Dec-2026 Metrics no longer sends Sleep More directly to the legacy deep
    ``Detail Sleep Information`` page.  More expands sub-metrics such as Awake
    time / REM time / HRV / Avg HR.  Tapping a sub-metric opens the common
    Day/Week/Month detail template (the uploaded Awake time page is one
    example).  This routine follows that real UI instead of forcing the old
    Sleep parser.
    """
    expanded_values, audit = _expand_sleep_and_collect_rows(driver)

    result = {
        "date": target_date.isoformat(),
        "expanded_values": expanded_values,
        "metrics": {},
        "errors": {},
        "observed_fields": sorted(audit.get("observed", set())),
        "status": "Pending",
    }

    # Only visit rows that were actually observed on this date.  This avoids
    # fabricating pages for unavailable measurements.
    for label_key, field in legacy_cards.SLEEP_DETAIL_ROWS.items():
        if field not in audit.get("observed", set()):
            continue

        display_label = legacy_cards.INSIGHT_ALL_HEADERS.get(field, label_key)
        row_value = expanded_values.get(field)
        try:
            return_to_metrics(driver)
            open_metrics_submetric_detail(
                driver,
                "sleep",
                display_label,
            )
            detail = extract_generic_metric_detail_current(
                driver,
                target_date,
                expected_label=display_label,
            )
            detail["summary_value"] = row_value
            result["metrics"][field] = detail
        except Exception as error:
            result["errors"][field] = f"{type(error).__name__}: {error}"
        finally:
            try:
                return_to_metrics(driver)
            except Exception:
                pass

    if result["metrics"]:
        result["status"] = "Extracted"
    elif expanded_values:
        result["status"] = "Summary rows only"
    else:
        result["status"] = "No Data"
    return result


def extract_sleep_apnea_metrics_detail_current(driver, target_date):
    """Extract Sleep Apnea directly from the expandable Metrics card.

    The Dec-2026 Metrics UI keeps Sleep Apnea as an inline expandable card.
    Its More control exposes deterministic insight_slide_title/value rows
    (ODI, Events count, duration, SpO2, <=90 scale).  Do not force this card
    into the legacy deep Sleep detail page.
    """
    open_metrics(driver)
    scroll_metrics_to_top(driver)

    record = {
        "date": target_date.isoformat(),
        "sleep_apnea_average": None,
        "sleep_apnea_classification": None,
        "sleep_apnea_summary_odi": None,
        "sleep_apnea_summary_events_count": None,
        "sleep_apnea_odi": None,
        "sleep_apnea_events_count": None,
        "sleep_apnea_max_duration": None,
        "sleep_apnea_mean_duration": None,
        "sleep_apnea_spo2": None,
        "sleep_apnea_le90_scale": None,
        "status": "Pending",
    }
    audit = legacy_cards._new_audit("sleep_apnea")

    info = legacy_cards._locate_card(
        driver, legacy_cards.CARD_SPECS["sleep_apnea"]["aliases"]
    )
    if not info:
        record["status"] = "Not present"
        return record

    audit["found"] = True
    audit["title"] = info.get("title")
    legacy_cards._read_sleep_apnea_summary(info["card"], record, audit)

    audit["expanded"] = legacy_cards._expand_located_card(
        driver,
        legacy_cards.CARD_SPECS["sleep_apnea"]["aliases"],
        legacy_cards.SLEEP_APNEA_DETAIL_ROWS,
    )

    if audit["expanded"]:
        legacy_cards._collect_detail_rows(
            driver,
            record,
            audit,
            legacy_cards.SLEEP_APNEA_DETAIL_ROWS,
            max_scrolls=24,
        )

    # Preserve the legacy deterministic fallback: summary ODI / Events may be
    # omitted in the compact card even though the expanded row is present.
    if record.get("sleep_apnea_summary_odi") is None and record.get("sleep_apnea_odi") is not None:
        record["sleep_apnea_summary_odi"] = record["sleep_apnea_odi"]
    if (
        record.get("sleep_apnea_summary_events_count") is None
        and record.get("sleep_apnea_events_count") is not None
    ):
        record["sleep_apnea_summary_events_count"] = record["sleep_apnea_events_count"]

    try:
        legacy_cards._collapse_current_expanded_card(driver)
    except Exception:
        pass

    valued = [
        key for key, value in record.items()
        if key not in {"date", "status"} and value not in {None, "", "--"}
    ]
    observed = sorted(audit.get("observed", set()))
    record["observed_fields"] = observed
    record["structure_observed"] = bool(observed)
    record["status"] = "Extracted" if valued else "No Data"
    return record



def extract_body_energy_metrics_detail_current(driver, target_date):
    """Extract Body Energy by reusing the validated legacy inline-card parser.

    The Dec-2026 Metrics page still uses the old ``insight_rv`` card hierarchy.
    Body Energy's local ``More`` expands deterministic
    ``insight_slide_title`` / ``insight_slide_value`` rows in place, so the
    existing ``insight_all.extract_body_energy_card`` implementation is the
    correct parser here.

    This deliberately does NOT use dedicated-page IDs such as ``max_energy`` /
    ``min_energy``; those belong to a different Body Energy view and are not
    present after the Metrics card's inline expansion.
    """
    return_to_metrics(driver)
    open_metrics(driver)

    record = _empty_summary_record(target_date)
    audit = legacy_cards.extract_body_energy_card(driver, record)

    detail_rows = {
        "Maximum": record.get("body_energy_maximum"),
        "Minimum": record.get("body_energy_minimum"),
        "Restored": record.get("body_energy_restored"),
        "Expended": record.get("body_energy_expended"),
        "Max mental stress": record.get("body_energy_max_mental_stress"),
        "Mean mental stress": record.get("body_energy_mean_mental_stress"),
        "Max physical stress": record.get("body_energy_max_physical_stress"),
        "Mean physical stress": record.get("body_energy_mean_physical_stress"),
    }
    detail_rows = {
        key: value for key, value in detail_rows.items()
        if value not in {None, ""}
    }

    # Keep the compact names expected by the Metrics V2 test, while retaining
    # all expanded Body Energy rows for the later Excel integration.
    result = {
        "date": target_date.isoformat(),
        "maximum": record.get("body_energy_maximum"),
        "minimum": record.get("body_energy_minimum"),
        "restored": record.get("body_energy_restored"),
        "expended": record.get("body_energy_expended"),
        "max_mental_stress": record.get("body_energy_max_mental_stress"),
        "mean_mental_stress": record.get("body_energy_mean_mental_stress"),
        "max_physical_stress": record.get("body_energy_max_physical_stress"),
        "mean_physical_stress": record.get("body_energy_mean_physical_stress"),
        "detail_rows": detail_rows,
        "observed_fields": sorted(audit.get("observed", set())),
        "source": "Metrics > Body Energy > More (legacy inline-row parser)",
    }

    valued = [
        value for key, value in result.items()
        if key not in {"date", "detail_rows", "observed_fields", "source"}
        and value not in {None, "", "--"}
    ]
    result["status"] = (
        "Extracted"
        if valued or result["observed_fields"]
        else "No Data"
    )
    return result


def extract_bp_forecast_metrics_detail_current(driver, target_date):
    """Extract the BP Forecast card from the Metrics feed.

    The redesigned Metrics feed keeps BP Forecasts in the same expandable
    ``insight_rv`` card structure as the other inline modules.  Reuse the
    resource-id-backed BP row parser instead of the old Daily Flow navigation.
    """
    open_metrics(driver)
    scroll_metrics_to_top(driver)

    record = _empty_summary_record(target_date)
    audit = legacy_cards.extract_bp_forecast_card(driver, record)
    observed = sorted(audit.get("observed", set()))
    valued = [
        key for key, value in record.items()
        if key not in {"date", "status"}
        and value not in {None, "", "--"}
    ]

    return {
        "date": target_date.isoformat(),
        "bp_forecast_measurement_time": record.get(
            "bp_forecast_measurement_time"
        ),
        "bp_forecast_sbp": record.get("bp_forecast_sbp"),
        "bp_forecast_dbp": record.get("bp_forecast_dbp"),
        "bp_forecast_avg_dbp": record.get("bp_forecast_avg_dbp"),
        "bp_forecast_min_dbp": record.get("bp_forecast_min_dbp"),
        "bp_forecast_avg_sbp": record.get("bp_forecast_avg_sbp"),
        "bp_forecast_max_sbp": record.get("bp_forecast_max_sbp"),
        "observed_fields": observed,
        "source": "Metrics > BP Forecasts inline card",
        "status": "Extracted" if valued else "No Data",
    }


def extract_hrv_via_sleep_metric_current(driver, target_date):
    """Open the already-validated Sleep -> HRV generic detail page.

    HRV appears both as its own Metrics concept and as a Sleep expanded
    sub-metric.  The text label 'HRV' is therefore ambiguous in the feed.
    The Sleep sub-metric route was validated end-to-end in V2.2 and lands on
    the same generic Today/30-day HRV page, so use that deterministic route.
    """
    return_to_metrics(driver)
    open_metrics_submetric_detail(driver, "sleep", "HRV")
    detail = extract_generic_metric_detail_current(
        driver, target_date, expected_label="HRV"
    )
    detail["source"] = "Metrics > Sleep > HRV"
    return detail


def _is_legacy_hrv_detail(driver):
    return bool(driver.find_elements(
        AppiumBy.ID, "com.circul.zg29:id/sleep_hrv_nested"
    ))

def extract_module_detail_current_date(driver, module, target_date):
    """Open the requested Metrics module using its REAL module-level route."""
    if module == "sleep":
        try:
            return extract_sleep_module_detail_current(driver, target_date)
        finally:
            return_to_metrics(driver)

    if module == "activity":
        try:
            open_metrics_module_card_detail(driver, "activity")
            result = extract_activity_current_date(driver, target_date)
            workout_summaries, workout_details = extract_workouts_current_date(
                driver,
                WebDriverWait(driver, 10),
                target_date,
            )
            result["workout_summaries"] = workout_summaries
            result["workout_details"] = workout_details
            result["source"] = "Metrics > Activity module"
            result["page_title"] = _current_page_title(driver)
            return result
        finally:
            return_to_metrics(driver)

    if module == "body_energy":
        try:
            return extract_body_energy_metrics_detail_current(driver, target_date)
        finally:
            return_to_metrics(driver)

    if module == "hrv":
        try:
            return extract_hrv_module_detail_current(driver, target_date)
        finally:
            return_to_metrics(driver)

    if module == "sleep_apnea":
        try:
            return extract_sleep_apnea_metrics_detail_current(driver, target_date)
        finally:
            return_to_metrics(driver)

    if module == "bp_forecast":
        try:
            return extract_bp_forecast_metrics_detail_current(driver, target_date)
        finally:
            return_to_metrics(driver)

    raise ValueError(f"No detail parser registered for {module}")


def extract_metrics_v2_current_date(driver, target_date):
    """Extract Metrics card summaries plus dedicated detail pages for one date."""
    print("\n" + "#" * 70)
    print(f"METRICS V2 DATE: {target_date.isoformat()}")
    print("#" * 70)

    open_metrics(driver)
    scroll_metrics_to_top(driver)

    summary = extract_metrics_summary_current_date(driver, target_date)
    nap_details = []
    try:
        # Nap is entered from the expanded Sleep summary card, not from the
        # standalone Sleep detail page.
        nap_details = extract_naps_current_date(driver, target_date)
    except Exception as error:
        print(
            "METRICS NAP DETAIL ERROR:",
            type(error).__name__,
            error,
        )
    details = {}
    detail_status = {}

    for module in DETAIL_MODULES:
        try:
            details[module] = extract_module_detail_current_date(driver, module, target_date)
            result = details[module] or {}
            detail_status[module] = (
                result.get("status")
                or result.get("detail_status")
                or "Unknown"
            )
        except Exception as error:
            details[module] = None
            detail_status[module] = f"Failed: {type(error).__name__}: {error}"
            print(f"METRICS V2 DETAIL ERROR [{module}]: {detail_status[module]}")
            try:
                driver.save_screenshot(f"debug_metrics_v2_{module}_{target_date.isoformat()}.png")
                with open(
                    f"debug_metrics_v2_{module}_{target_date.isoformat()}.xml",
                    "w",
                    encoding="utf-8",
                ) as file:
                    file.write(driver.page_source)
            except Exception:
                pass
            try:
                return_to_metrics(driver)
            except Exception:
                pass

    return {
        "date": target_date.isoformat(),
        "summary": summary["record"],
        "summary_status": summary["module_status"],
        "details": details,
        "nap_details": nap_details,
        "detail_status": detail_status,
    }


def extract_all_metrics_v2_records(driver, wait):
    """Run the Metrics-only workflow for START_DATE..END_DATE."""
    records = []
    open_metrics(driver)

    for target_date in date_range(START_DATE, END_DATE):
        open_metrics(driver)
        scroll_metrics_to_top(driver)
        open_calendar(driver, wait)
        select_date(driver, wait, target_date)
        time.sleep(1.0)
        records.append(extract_metrics_v2_current_date(driver, target_date))

    return records
