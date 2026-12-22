"""Sleep/Nap/Sleep Apnea discovery and detail extraction.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import re
import time
from appium.webdriver.common.appiumby import AppiumBy
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from .navigation import get_daily_flow_items, wait_for_daily_flow
from .ui_helpers import _find_xml_nodes_by_resource_id, _parse_current_android_hierarchy, _xml_text_values, get_optional_text_by_id, parse_duration_percent, parse_first_number, parse_sleep_period_text


def get_sleep_card_title(item):
    """
    Return one of the supported Daily Flow sleep card titles.

    Primary path:
        daily_flow_sleep_title resource-id

    Fallback:
        inspect TextViews inside the clickable card. This makes
        Sleep Apnea discovery more robust if the app uses a
        slightly different card layout.
    """

    title_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_title"
    )

    if title_elements:
        title = (
            title_elements[0]
            .text
            .strip()
        )

        if title.lower() in {
            "nap",
            "sleep tracking",
            "sleep apnea"
        }:
            return title

    text_elements = item.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.TextView"
    )

    for element in text_elements:
        text = element.text.strip()

        if text.lower() in {
            "nap",
            "sleep tracking",
            "sleep apnea"
        }:
            return text

    return None


def get_sleep_card_time(item):
    time_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_time"
    )

    if time_elements:
        return (
            time_elements[0]
            .text
            .strip()
        )

    # Conservative fallback: look for a standalone HH:MM value.
    text_elements = item.find_elements(
        AppiumBy.CLASS_NAME,
        "android.widget.TextView"
    )

    for element in text_elements:
        text = element.text.strip()

        if re.fullmatch(
            r"\d{1,2}:\d{2}",
            text
        ):
            return text

    return ""


def get_sleep_card_duration(item):
    duration_elements = item.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "daily_flow_sleep_duration"
    )

    if duration_elements:
        return (
            duration_elements[0]
            .text
            .strip()
        )

    return ""


def make_empty_sleep_detail_fields():
    """
    Shared field set for both normal Sleep tracking and the
    conditional Sleep Apnea detail page.
    """

    return {
        # Top summary / template basics
        "sdnn":
            None,

        "odi":
            None,

        "summary_avg_hr":
            None,

        "avg_spo2":
            None,

        # Existing indicators kept internally
        "skin_temp_change":
            None,

        "sleep_recovery":
            None,

        "sdnn_change":
            None,

        # Sleep Debt / time ranges
        "sleep_duration_time":
            None,

        # The current inspected Android hierarchy does not expose
        # a reliable structured value for "Still Needed Time".
        "still_needed_time":
            None,

        "sleep_apnea_time_range":
            None,

        "nap_time_range":
            None,

        # Sleep stages
        "time_asleep":
            None,

        "sleep_period":
            None,

        "tracking_time":
            None,

        "awake_duration":
            None,

        "awake_percent":
            None,

        "rem_duration":
            None,

        "rem_percent":
            None,

        "light_duration":
            None,

        "light_percent":
            None,

        "deep_duration":
            None,

        "deep_percent":
            None,

        # SpO2 Trend
        "spo2_lt95_time":
            None,

        "spo2_lt90_time":
            None,

        "spo2_lt85_time":
            None,

        "spo2_lt80_time":
            None,

        "spo2_lt70_time":
            None,

        "spo2_lt60_time":
            None,

        "spo2_lt95_percent":
            None,

        "spo2_lt90_percent":
            None,

        "spo2_lt85_percent":
            None,

        "spo2_lt80_percent":
            None,

        "spo2_lt70_percent":
            None,

        "spo2_lt60_percent":
            None,

        "spo2_below_90_total_duration":
            None,

        # ODI Event Statistics
        "odi_lt95_frequency":
            None,

        "odi_lt90_frequency":
            None,

        "odi_lt85_frequency":
            None,

        "odi_lt80_frequency":
            None,

        "odi_lt70_frequency":
            None,

        "odi_lt60_frequency":
            None,

        "odi_lt95_percent":
            None,

        "odi_lt90_percent":
            None,

        "odi_lt85_percent":
            None,

        "odi_lt80_percent":
            None,

        "odi_lt70_percent":
            None,

        "odi_lt60_percent":
            None,

        "apnea_counts":
            None,

        # Heart rate
        "hr_avg":
            None,

        "hr_max":
            None,

        "hr_lowest":
            None,

        # Respiratory rate
        "resp_avg":
            None,

        "resp_max":
            None,

        "resp_lowest":
            None,

        # Sleep skin temperature
        "skin_temp_avg":
            None,

        "skin_temp_max":
            None,

        "skin_temp_lowest":
            None,

        "skin_temp_unit":
            None,

        "detail_status":
            None
    }


def extract_visible_sleep_records(
    driver,
    target_date
):
    """
    Discover visible sleep-related Daily Flow cards.

    Supported types:
        Nap
        Sleep tracking
        Sleep Apnea

    Nap remains summary-only.

    Sleep tracking and Sleep Apnea both open
    Detail Sleep Information and are enriched later.
    """

    records = []

    items = get_daily_flow_items(
        driver
    )

    for item in items:
        title = get_sleep_card_title(
            item
        )

        if title is None:
            continue

        try:
            time_text = get_sleep_card_time(
                item
            )

            duration_text = (
                get_sleep_card_duration(
                    item
                )
            )

            record = {
                "date":
                    target_date.isoformat(),

                "time":
                    time_text,

                "type":
                    title,

                "duration":
                    duration_text
            }

            record.update(
                make_empty_sleep_detail_fields()
            )

            if (
                title.lower()
                in {
                    "sleep tracking",
                    "sleep apnea"
                }
            ):
                record[
                    "detail_status"
                ] = "Pending"

            else:
                record[
                    "detail_status"
                ] = "Summary only"

            records.append(
                record
            )

            print(
                f"Sleep item found: "
                f"{time_text or '(no time)'} | "
                f"{title} | "
                f"Duration={duration_text or '(not exposed)'}"
            )

        except Exception as error:
            print(
                f"Could not parse "
                f"{title} summary:",
                error
            )

    return records


def collect_sleep_time_ranges(
    driver,
    detail
):
    """
    The detail page uses sleep_child_nap_rv for time-range cards.
    Each entry exposes:
        nap_time
        nap_text_type

    The type may be "Sleep Apnea" or "Nap".
    """

    containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "sleep_child_nap_rv"
    )

    if not containers:
        return

    apnea_ranges = []
    nap_ranges = []

    for container in containers:
        items = container.find_elements(
            AppiumBy.XPATH,
            "./*"
        )

        # Normal case: each recycler child contains one pair.
        for item in items:
            time_elements = item.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "nap_time"
            )

            type_elements = item.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/"
                "nap_text_type"
            )

            if (
                not time_elements
                or not type_elements
            ):
                continue

            time_range = (
                time_elements[0]
                .text
                .strip()
            )

            record_type = (
                type_elements[0]
                .text
                .strip()
                .lower()
            )

            if (
                record_type
                == "sleep apnea"
                and time_range
            ):
                apnea_ranges.append(
                    time_range
                )

            elif (
                record_type
                == "nap"
                and time_range
            ):
                nap_ranges.append(
                    time_range
                )

        # Fallback for a flatter hierarchy.
        if (
            not apnea_ranges
            and not nap_ranges
        ):
            time_elements = (
                container.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "nap_time"
                )
            )

            type_elements = (
                container.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/"
                    "nap_text_type"
                )
            )

            for (
                time_element,
                type_element
            ) in zip(
                time_elements,
                type_elements
            ):
                time_range = (
                    time_element
                    .text
                    .strip()
                )

                record_type = (
                    type_element
                    .text
                    .strip()
                    .lower()
                )

                if (
                    record_type
                    == "sleep apnea"
                    and time_range
                ):
                    apnea_ranges.append(
                        time_range
                    )

                elif (
                    record_type
                    == "nap"
                    and time_range
                ):
                    nap_ranges.append(
                        time_range
                    )

    if apnea_ranges:
        detail[
            "sleep_apnea_time_range"
        ] = "; ".join(
            dict.fromkeys(
                apnea_ranges
            )
        )

    if nap_ranges:
        detail[
            "nap_time_range"
        ] = "; ".join(
            dict.fromkeys(
                nap_ranges
            )
        )


def collect_spo2_trend_values(
    driver,
    detail
):
    """
    Parse every structured row exposed under SpO2 Trend.

    Example XML row:
        <95% | 7h48min | 70.3%

    Thresholds supported by the requested template:
        <95, <90, <85, <80, <70, <60

    Important:
    The CIRCUL app may omit conditional rows that do not apply.
    Such rows remain None/blank rather than being invented as 0.
    """

    root = (
        _parse_current_android_hierarchy(
            driver
        )
    )

    legend_id = (
        "com.circul.zg29:id/"
        "ll_spo2_duration_legend"
    )

    containers = (
        _find_xml_nodes_by_resource_id(
            root,
            legend_id
        )
    )

    for container in containers:

        # Each direct child is one threshold row.
        for row in list(
            container
        ):

            values = (
                _xml_text_values(
                    row
                )
            )

            if len(values) < 3:
                continue

            threshold_match = re.search(
                r"<\s*(95|90|85|80|70|60)\s*%",
                values[0]
            )

            if not threshold_match:
                continue

            threshold = (
                threshold_match
                .group(1)
            )

            time_value = (
                values[1]
                .strip()
            )

            percent_value = (
                parse_first_number(
                    values[2]
                )
            )

            if time_value:
                detail[
                    f"spo2_lt{threshold}_time"
                ] = time_value

            if (
                percent_value
                is not None
            ):
                detail[
                    f"spo2_lt{threshold}_percent"
                ] = percent_value

    # --------------------------------------------------------
    # Total duration below 90%
    # --------------------------------------------------------

    total_duration = None

    total_id = (
        "com.circul.zg29:id/"
        "sleep_odi_o2_all_time"
    )

    total_nodes = (
        _find_xml_nodes_by_resource_id(
            root,
            total_id
        )
    )

    for node in total_nodes:
        value = (
            node.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            total_duration = value
            break

    # Fallback to Appium ID lookup in case the XML parser
    # did not see the node in this viewport.
    if not total_duration:
        total_duration = (
            get_optional_text_by_id(
                driver,
                total_id
            )
        )

    if total_duration:

        detail[
            "spo2_below_90_total_duration"
        ] = total_duration

        # The template has both "<90% Time" and the explicitly
        # labeled "Total duration of blood oxygen less than 90%".
        # When the <90% legend row is not exposed reliably but
        # the explicit total-duration value is exposed, use that
        # equivalent duration as a safe fallback.
        if (
            detail.get(
                "spo2_lt90_time"
            )
            is None
        ):
            detail[
                "spo2_lt90_time"
            ] = total_duration


def collect_odi_event_values(
    driver,
    detail
):
    """
    Parse every structured ODI Event Statistics row.

    Example XML row:
        SpO2 <95% | Frequency 70 | 45.75%

    Thresholds supported:
        <95, <90, <85, <80, <70, <60

    Rows not exposed by CIRCUL remain blank.
    """

    root = (
        _parse_current_android_hierarchy(
            driver
        )
    )

    legend_id = (
        "com.circul.zg29:id/"
        "ll_odi_event_legend"
    )

    containers = (
        _find_xml_nodes_by_resource_id(
            root,
            legend_id
        )
    )

    for container in containers:

        for row in list(
            container
        ):

            values = (
                _xml_text_values(
                    row
                )
            )

            if len(values) < 3:
                continue

            threshold_match = re.search(
                r"<\s*(95|90|85|80|70|60)\s*%",
                values[0]
            )

            if not threshold_match:
                continue

            threshold = (
                threshold_match
                .group(1)
            )

            frequency = (
                parse_first_number(
                    values[1]
                )
            )

            percent = (
                parse_first_number(
                    values[2]
                )
            )

            if (
                frequency
                is not None
            ):
                detail[
                    f"odi_lt{threshold}_frequency"
                ] = frequency

            if percent is not None:
                detail[
                    f"odi_lt{threshold}_percent"
                ] = percent

    # --------------------------------------------------------
    # Apnea counts
    # --------------------------------------------------------

    apnea_count = None

    apnea_id = (
        "com.circul.zg29:id/"
        "sleep_odi_apnea_count"
    )

    apnea_nodes = (
        _find_xml_nodes_by_resource_id(
            root,
            apnea_id
        )
    )

    for node in apnea_nodes:
        value = (
            node.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            apnea_count = (
                parse_first_number(
                    value
                )
            )
            break

    if apnea_count is None:

        apnea_count_text = (
            get_optional_text_by_id(
                driver,
                apnea_id
            )
        )

        if apnea_count_text:
            apnea_count = (
                parse_first_number(
                    apnea_count_text
                )
            )

    if apnea_count is not None:
        detail[
            "apnea_counts"
        ] = apnea_count


def collect_sleep_debt_values(
    driver,
    detail
):
    """
    Structured value currently exposed under the Sleep Debt
    recommendation section.

    The inspected hierarchy exposes "Sleep duration" through
    insight_sleep_duration.

    "Still Needed Time" appears in the requested spreadsheet
    template, but the current Metrics Sleep summary and the
    ``sleep_child_track`` detail container expose no text or value
    resource for it. Keep it blank rather than imputing or hard-coding
    a value such as ``0min``.
    """

    sleep_duration = (
        get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            "insight_sleep_duration"
        )
    )

    if sleep_duration:
        detail[
            "sleep_duration_time"
        ] = sleep_duration


def collect_norm_indicator_values(
    driver,
    detail
):
    """
    Collect structured indicator cards such as:

        Skin Temperature -> -6.8°F
        Sleep recovery    -> 94.9
        SDNN              -> +17.5ms

    These items share the same title/value resource IDs.
    """

    containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "sleep_child_norm_rv"
    )

    if not containers:
        return

    container = containers[0]

    items = container.find_elements(
        AppiumBy.XPATH,
        './*'
    )

    for item in items:
        title_elements = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "item_norm_title_text"
        )

        value_elements = item.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "item_norm_title_value"
        )

        if (
            not title_elements
            or not value_elements
        ):
            continue

        title = (
            title_elements[0]
            .text
            .strip()
            .lower()
        )

        value = (
            value_elements[0]
            .text
            .strip()
        )

        if not value:
            continue

        if title == "skin temperature":
            detail[
                "skin_temp_change"
            ] = value

        elif title == "sleep recovery":
            detail[
                "sleep_recovery"
            ] = value

        elif title == "sdnn":
            detail[
                "sdnn_change"
            ] = value


def collect_sleep_stage_values(
    driver,
    detail
):
    stage_containers = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "state_detail"
    )

    if not stage_containers:
        return

    container = stage_containers[0]

    titles = container.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "tv_title"
    )

    messages = container.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/"
        "tv_message"
    )

    for (
        title_element,
        message_element
    ) in zip(
        titles,
        messages
    ):
        title = (
            title_element
            .text
            .strip()
            .replace(":", "")
            .lower()
        )

        message = (
            message_element
            .text
            .strip()
        )

        (
            duration,
            percent
        ) = parse_duration_percent(
            message
        )

        if title == "awake":
            detail[
                "awake_duration"
            ] = duration

            detail[
                "awake_percent"
            ] = percent

        elif title == "rem":
            detail[
                "rem_duration"
            ] = duration

            detail[
                "rem_percent"
            ] = percent

        elif title == "light":
            detail[
                "light_duration"
            ] = duration

            detail[
                "light_percent"
            ] = percent

        elif title == "deep":
            detail[
                "deep_duration"
            ] = duration

            detail[
                "deep_percent"
            ] = percent


def collect_current_sleep_detail_view(
    driver,
    detail
):
    """
    Collect any Sleep tracking / Sleep Apnea detail fields
    currently present in the Android UI hierarchy.
    """

    # --------------------------------------------------------
    # Top summary: normal Sleep tracking
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_dial_left_hrv_sdnn"
    )

    if value:
        detail["sdnn"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_dial_left_avg_hr"
    )

    if value:
        detail[
            "summary_avg_hr"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Top summary: conditional Sleep Apnea page
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_left_hrv_sdnn"
    )

    if value:
        detail["sdnn"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_left_avg_hr"
    )

    if value:
        detail[
            "summary_avg_hr"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_right_odi"
    )

    if value:
        detail[
            "odi"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_apnea_dial_right_avg_o2"
    )

    if value:
        detail[
            "avg_spo2"
        ] = parse_first_number(
            value
        )

    # Fallback: Blood oxygen statistics also exposes Avg SpO2.
    if (
        detail.get(
            "avg_spo2"
        )
        is None
    ):
        value = get_optional_text_by_id(
            driver,
            "com.circul.zg29:id/"
            "tv_spo2_avg"
        )

        if value:
            detail[
                "avg_spo2"
            ] = parse_first_number(
                value
            )

    # --------------------------------------------------------
    # Indicator cards
    # --------------------------------------------------------

    collect_norm_indicator_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Sleep Debt / session ranges
    # --------------------------------------------------------

    collect_sleep_debt_values(
        driver,
        detail
    )

    collect_sleep_time_ranges(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Sleep stages summary
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_child_stages_eff_time"
    )

    if value:
        detail[
            "time_asleep"
        ] = value

    period_text = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "sleep_child_stages_two_time"
    )

    if period_text:
        (
            sleep_period,
            tracking_time
        ) = parse_sleep_period_text(
            period_text
        )

        if sleep_period:
            detail[
                "sleep_period"
            ] = sleep_period

        if tracking_time:
            detail[
                "tracking_time"
            ] = tracking_time

    # --------------------------------------------------------
    # Awake / REM / Light / Deep
    # --------------------------------------------------------

    collect_sleep_stage_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Conditional SpO2 / ODI sections
    # --------------------------------------------------------

    collect_spo2_trend_values(
        driver,
        detail
    )

    collect_odi_event_values(
        driver,
        detail
    )

    # --------------------------------------------------------
    # Heart Rate
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_ave"
    )

    if value:
        detail["hr_avg"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_max"
    )

    if value:
        detail["hr_max"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_pr_min"
    )

    if value:
        detail[
            "hr_lowest"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Respiratory Rate
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_ave"
    )

    if value:
        detail["resp_avg"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_max"
    )

    if value:
        detail["resp_max"] = (
            parse_first_number(
                value
            )
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_breath_min"
    )

    if value:
        detail[
            "resp_lowest"
        ] = parse_first_number(
            value
        )

    # --------------------------------------------------------
    # Sleep Skin Temperature
    # --------------------------------------------------------

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_avg"
    )

    if value:
        detail[
            "skin_temp_avg"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_max"
    )

    if value:
        detail[
            "skin_temp_max"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_min"
    )

    if value:
        detail[
            "skin_temp_lowest"
        ] = parse_first_number(
            value
        )

    value = get_optional_text_by_id(
        driver,
        "com.circul.zg29:id/"
        "tv_sleep_detail_temp_avg_unit"
    )

    if value:
        detail[
            "skin_temp_unit"
        ] = value



def get_sleep_detail_scroll_view(driver):
    """
    Return the best vertical scroll container for Detail Sleep Information.

    Primary path keeps the historically validated sleep_nested id. Normal
    Sleep tracking pages can sometimes expose a different/late hierarchy,
    so fall back to a visible ScrollView/NestedScrollView while explicitly
    avoiding the horizontal tab RecyclerView and ViewPager.
    """

    preferred = driver.find_elements(
        AppiumBy.ID,
        "com.circul.zg29:id/sleep_nested"
    )

    for element in preferred:
        try:
            if element.is_displayed():
                return element
        except Exception:
            continue

    candidates = []

    # Native ScrollView is what previous inspected Sleep pages used.
    for class_name in (
        "android.widget.ScrollView",
        "androidx.core.widget.NestedScrollView",
    ):
        try:
            elements = driver.find_elements(
                AppiumBy.CLASS_NAME,
                class_name
            )
        except Exception:
            elements = []

        for element in elements:
            try:
                if not element.is_displayed():
                    continue

                rect = element.rect

                # Ignore tiny controls; the Sleep content occupies most of
                # the screen vertically.
                if rect.get("height", 0) < 450:
                    continue

                candidates.append(
                    (
                        rect.get("width", 0)
                        * rect.get("height", 0),
                        element,
                    )
                )
            except Exception:
                continue

    if candidates:
        candidates.sort(
            key=lambda item: item[0],
            reverse=True
        )
        return candidates[0][1]

    # Last element-based fallback: only consider scrollable containers that
    # are not known horizontal/navigation containers.
    try:
        elements = driver.find_elements(
            AppiumBy.XPATH,
            '//*[@scrollable="true"]'
        )
    except Exception:
        elements = []

    for element in elements:
        try:
            cls = element.get_attribute("class") or ""
            rid = element.get_attribute("resource-id") or ""
            rect = element.rect

            if (
                "ViewPager" in cls
                or "RecyclerView" in cls
                or rid.endswith("sp_rv_tab")
                or rid.endswith("sleep_vp")
            ):
                continue

            if (
                element.is_displayed()
                and rect.get("height", 0) >= 450
            ):
                return element
        except Exception:
            continue

    return None


def wait_for_sleep_detail_content(driver, timeout=6):
    """Wait until the Sleep detail shell/content has actually rendered."""

    deadline = time.time() + timeout

    while time.time() < deadline:
        try:
            # The title proves navigation succeeded.
            titles = driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                'new UiSelector().text("Detail Sleep Information")'
            )

            if not titles:
                time.sleep(0.25)
                continue

            # Any of these indicates the content hierarchy has arrived.
            if driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/sleep_nested"
            ):
                return True

            if driver.find_elements(
                AppiumBy.ID,
                "com.circul.zg29:id/sleep_vp"
            ):
                return True

            if get_sleep_detail_scroll_view(driver) is not None:
                return True

            # Some normal Sleep pages expose the data before a stable
            # scroll-container node. A known detail field is enough.
            known_ids = (
                "sleep_child_nap_rv",
                "tv_pr_ave",
                "tv_breath_ave",
                "tv_sleep_detail_temp_avg",
            )

            for short_id in known_ids:
                if driver.find_elements(
                    AppiumBy.ID,
                    "com.circul.zg29:id/" + short_id
                ):
                    return True

        except Exception:
            pass

        time.sleep(0.25)

    # If the title is still visible, navigation succeeded even if Android
    # has not exposed a canonical scroll node. The bounded-gesture fallback
    # below can still move the page.
    try:
        return bool(
            driver.find_elements(
                AppiumBy.ANDROID_UIAUTOMATOR,
                'new UiSelector().text("Detail Sleep Information")'
            )
        )
    except Exception:
        return False


def scroll_sleep_detail_once(
    driver,
    direction="down",
    percent=0.30,
):
    """
    Move Detail Sleep Information one vertical step.

    Use sleep_nested/a visible ScrollView when Android exposes it. If it
    does not, use a bounded gesture inside the page body. This prevents a
    missing sleep_nested node from aborting normal Sleep/Nap extraction.
    """

    before = driver.page_source
    scroll_view = get_sleep_detail_scroll_view(driver)

    if scroll_view is not None:
        try:
            driver.execute_script(
                "mobile: scrollGesture",
                {
                    "elementId": scroll_view.id,
                    "direction": direction,
                    "percent": percent,
                }
            )
            time.sleep(0.55)

            if driver.page_source != before:
                return True
        except Exception:
            pass

    # Container-independent fallback. Keep the gesture inside the content
    # area and above bottom navigation/toolbars.
    try:
        size = driver.get_window_size()
        width = size["width"]
        height = size["height"]

        driver.execute_script(
            "mobile: scrollGesture",
            {
                "left": int(width * 0.07),
                "top": int(height * 0.18),
                "width": int(width * 0.86),
                "height": int(height * 0.68),
                "direction": direction,
                "percent": percent,
            }
        )
        time.sleep(0.55)

        if driver.page_source != before:
            return True
    except Exception:
        pass

    # Final fallback uses a physical swipe. scroll down == finger swipes up.
    try:
        size = driver.get_window_size()
        width = size["width"]
        height = size["height"]

        swipe_direction = (
            "up"
            if direction == "down"
            else "down"
        )

        driver.execute_script(
            "mobile: swipeGesture",
            {
                "left": int(width * 0.07),
                "top": int(height * 0.18),
                "width": int(width * 0.86),
                "height": int(height * 0.68),
                "direction": swipe_direction,
                "percent": min(max(percent, 0.25), 0.75),
            }
        )
        time.sleep(0.55)
    except Exception:
        return False

    return driver.page_source != before

def extract_sleep_detail(driver):
    """
    Extract structured data from normal Sleep tracking or Sleep Apnea.

    The historical layout exposes sleep_nested, but some normal Sleep
    tracking pages render a different/late hierarchy. The extractor now
    waits for detail content and uses a robust vertical-scroll fallback
    rather than treating a missing sleep_nested node as fatal.
    """

    detail = make_empty_sleep_detail_fields()
    detail["detail_status"] = "Extracted"

    # Give the normal Sleep page time to finish rendering after its title
    # first appears. Sleep Apnea usually renders faster, but this is safe for
    # both layouts.
    wait_for_sleep_detail_content(
        driver,
        timeout=6
    )

    max_scrolls = 20
    any_value_seen = False

    for scroll_number in range(max_scrolls):
        collect_current_sleep_detail_view(
            driver,
            detail
        )

        any_value_seen = any(
            value not in {None, ""}
            for key, value in detail.items()
            if key != "detail_status"
        ) or any_value_seen

        moved = scroll_sleep_detail_once(
            driver,
            direction="down",
            percent=0.30,
        )

        print(
            f"Sleep detail scroll "
            f"{scroll_number + 1}; "
            f"moved={moved}"
        )

        if not moved:
            break

    collect_current_sleep_detail_view(
        driver,
        detail
    )

    any_value_seen = any(
        value not in {None, ""}
        for key, value in detail.items()
        if key != "detail_status"
    ) or any_value_seen

    if not any_value_seen:
        detail["detail_status"] = "No structured Sleep detail values found"

    print("\nSleep detail extracted:")

    for key, value in detail.items():
        print(
            f"  {key}: {value}"
        )

    return detail


def find_sleep_card(
    driver,
    record
):
    """
    Re-find a Daily Flow sleep card after returning from detail.

    Matching priority:
        Type
        Time when available
        Duration when available
    """

    items = get_daily_flow_items(
        driver
    )

    for item in items:
        title_text = get_sleep_card_title(
            item
        )

        if title_text is None:
            continue

        if (
            title_text.lower()
            != record["type"].lower()
        ):
            continue

        time_text = get_sleep_card_time(
            item
        )

        duration_text = (
            get_sleep_card_duration(
                item
            )
        )

        if (
            record.get("time")
            and time_text
            and time_text
            != record["time"]
        ):
            continue

        if (
            record.get("duration")
            and duration_text
            and duration_text
            != record["duration"]
        ):
            continue

        return item

    return None


def extract_detail_for_sleep_record(
    driver,
    target_date,
    record,
    detail_page_hook=None,
    detail_page_hook_records=None
):
    """
    Sleep tracking and Sleep Apnea both open
    Detail Sleep Information.

    Nap summary cards remain summary-only in Daily Flow.

    When detail_page_hook is provided, normal Sleep tracking invokes that
    hook after the main Sleep detail has been extracted but BEFORE this
    function presses Back.  This lets Nap Detail reuse the already-open,
    date-correct Detail Sleep Information page.
    """

    record_type = (
        record["type"]
        .lower()
    )

    if record_type not in {
        "sleep tracking",
        "sleep apnea"
    }:
        record[
            "detail_status"
        ] = "Summary only"

        return record

    print(
        f"\nOpening "
        f"{record['type']} detail: "
        f"{record.get('time') or '(no time)'}"
    )

    card = find_sleep_card(
        driver,
        record
    )

    if card is None:
        record[
            "detail_status"
        ] = "Daily Flow card not found"

        print(
            "WARNING: Could not re-find "
            f"{record['type']} card."
        )

        return record

    card.click()

    try:
        WebDriverWait(
            driver,
            10
        ).until(
            EC.presence_of_element_located(
                (
                    AppiumBy.ANDROID_UIAUTOMATOR,
                    'new UiSelector().text('
                    '"Detail Sleep Information")'
                )
            )
        )

    except Exception:
        print(
            "WARNING: Detail Sleep Information "
            "did not open."
        )

        record[
            "detail_status"
        ] = "Detail page not opened"

        if not driver.find_elements(
            AppiumBy.ID,
            "com.circul.zg29:id/"
            "daily_flow_child_rv"
        ):
            driver.back()
            time.sleep(2)

        return record

    print(
        "Detail Sleep Information opened."
    )

    # The title can appear before the normal Sleep tracking content tree.
    # Wait for the detail body so we do not query sleep_nested too early.
    wait_for_sleep_detail_content(
        driver,
        timeout=6
    )

    try:
        detail = extract_sleep_detail(
            driver
        )

        record.update(
            detail
        )

        # ----------------------------------------------------
        # Nap Detail hook
        # ----------------------------------------------------
        # Only the normal Sleep tracking detail is used as the parent
        # source for Nap Detail.  This avoids duplicate Nap extraction
        # when a day also has a Sleep Apnea record.
        if (
            record_type == "sleep tracking"
            and detail_page_hook is not None
        ):
            try:
                hook_records = detail_page_hook(
                    driver,
                    target_date,
                    record
                )

                if (
                    detail_page_hook_records is not None
                    and hook_records
                ):
                    detail_page_hook_records.extend(
                        hook_records
                    )

            except Exception as hook_error:
                # Nap detail is additive. Never sacrifice an already
                # successful main Sleep record if one Nap fails.
                print(
                    "WARNING: Nap Detail extraction failed inside "
                    "the current Sleep detail:",
                    type(hook_error).__name__,
                    hook_error
                )

                try:
                    driver.save_screenshot(
                        f"debug_nap_inside_sleep_"
                        f"{target_date.isoformat()}.png"
                    )

                    with open(
                        f"debug_nap_inside_sleep_"
                        f"{target_date.isoformat()}.xml",
                        "w",
                        encoding="utf-8"
                    ) as file:
                        file.write(
                            driver.page_source
                        )
                except Exception:
                    pass

    except Exception as error:
        print(
            "ERROR while extracting "
            f"{record['type']} detail:",
            error
        )

        record[
            "detail_status"
        ] = (
            "Detail extraction failed: "
            f"{type(error).__name__}"
        )

        safe_time = (
            record.get(
                "time",
                "unknown"
            )
            .replace(":", "-")
        )

        safe_type = (
            record["type"]
            .replace(" ", "_")
        )

        try:
            driver.save_screenshot(
                f"debug_sleep_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}_"
                f"{safe_type}.png"
            )

            with open(
                f"debug_sleep_detail_"
                f"{target_date.isoformat()}_"
                f"{safe_time}_"
                f"{safe_type}.xml",
                "w",
                encoding="utf-8"
            ) as file:
                file.write(
                    driver.page_source
                )

        except Exception:
            pass

    finally:
        driver.back()

        time.sleep(2)

        wait_for_daily_flow(
            driver,
            timeout=10
        )

        print(
            "Returned to Daily Flow."
        )

    return record


def enrich_sleep_records_with_details(
    driver,
    target_date,
    records,
    detail_cache,
    detail_page_hook=None,
    detail_page_hook_records=None
):
    """
    Enrich Sleep tracking and Sleep Apnea records.

    Daily Flow Nap cards remain summary-only, while Nap Detail can be
    collected through detail_page_hook from the already-open normal Sleep
    tracking detail page.

    detail_cache prevents duplicate openings when Daily Flow
    viewports overlap during scrolling.
    """

    enriched = []

    for record in records:
        key = (
            record["date"],
            record.get("time"),
            record["type"],
            record.get("duration")
        )

        if (
            record["type"].lower()
            == "nap"
        ):
            record[
                "detail_status"
            ] = "Summary only"

            enriched.append(
                record
            )

            continue

        if key in detail_cache:
            record.update(
                detail_cache[key]
            )

            enriched.append(
                record
            )

            continue

        record = extract_detail_for_sleep_record(
            driver,
            target_date,
            record,
            detail_page_hook=detail_page_hook,
            detail_page_hook_records=detail_page_hook_records
        )

        if (
            record.get(
                "detail_status"
            )
            == "Extracted"
        ):
            detail_cache[key] = {
                field: value
                for field, value
                in record.items()
                if field not in {
                    "date",
                    "time",
                    "type",
                    "duration"
                }
            }

        enriched.append(
            record
        )

    return enriched
