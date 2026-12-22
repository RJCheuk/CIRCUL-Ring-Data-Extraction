"""Deterministic extraction of every requested value from the Insight feed.

This feature is intentionally additive: it does not modify the existing Sleep,
HRV, Activity, Body Energy, Heart Health, Daily Flow, or Nap extractors.

Each Insight card has its own extractor and its own exact field map.  Shared
code is limited to navigation (find card -> click its local More -> scroll the
expanded card -> collapse).  Expanded values are accepted only from CIRCUL's
``insight_slide_title`` / ``insight_slide_value`` row structure, which prevents
summary labels from being mistaken for detail rows (for example HRV RMSSD
change versus the real expanded RMSSD value).

Values are kept as CIRCUL displays them.  Explicit missing markers such as
``--`` remain observed fields but are exported as blank/None.
"""
import re
import time
import xml.etree.ElementTree as ET

from .calendar_utils import date_range, open_calendar, select_date
from .config import END_DATE, START_DATE
from .insight import (
    normalize_insight_raw_value,
    open_insight,
    scroll_insight_once,
    scroll_insight_to_top,
)
from .navigation import open_home


# ---------------------------------------------------------------------------
# Stable schema used by the insight_all worksheet and future comparison code.
# ---------------------------------------------------------------------------

INSIGHT_ALL_FIELDS = [
    "date",

    # Sleep
    "sleep_score",
    "sleep_sleep_duration",
    "sleep_still_needed",
    "sleep_suggestion_sleep_duration",
    "sleep_suggestion_bedtime",
    "sleep_bedtime",
    "sleep_wake_up",
    "sleep_awake_time",
    "sleep_rem_time",
    "sleep_light_time",
    "sleep_deep_time",
    "sleep_asleep_time",
    "sleep_efficiency",
    "sleep_body_movement",
    "sleep_hrv",
    "sleep_max_hr",
    "sleep_avg_hr",
    "sleep_avg_spo2",
    "sleep_recovery",
    *[f"sleep_nap_{index}" for index in range(1, 8)],

    # Activity
    "activity_score",
    "activity_steps_percent",
    "activity_time_percent",
    "activity_calories_percent",
    "activity_duration",
    "activity_steps",
    "activity_calories",
    "activity_time_progress",
    "activity_step_progress",
    "activity_cal_progress",
    "activity_resting_cal",
    *[f"activity_auto_detected_{index}" for index in range(1, 9)],

    # Body Energy
    "body_energy_score",
    "body_energy_restored_summary",
    "body_energy_expended_summary",
    "body_energy_maximum",
    "body_energy_minimum",
    "body_energy_restored",
    "body_energy_expended",
    "body_energy_max_mental_stress",
    "body_energy_mean_mental_stress",
    "body_energy_max_physical_stress",
    "body_energy_mean_physical_stress",

    # HRV
    "hrv_rmssd_change",
    "hrv_base",
    "hrv_sdnn",
    "hrv_sdann",
    "hrv_rmssd",
    "hrv_hfp",
    "hrv_lfp",
    "hrv_hf_lf",
    "hrv_summary_source",
    "hrv_detail_source",

    # Sleep Apnea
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

    # Heart Health Predictions
    "heart_health_score",
    "heart_health_average",
    "heart_health_avg_hr_active_summary",
    "heart_health_max_hr_summary",
    "heart_health_rest_hr_summary",
    "heart_health_avg_hr",
    "heart_health_max_hr",
    "heart_health_rest_hr",
    "heart_health_avg_hr_active",

    # BP Forecasts
    "bp_forecast_measurement_time",
    "bp_forecast_sbp",
    "bp_forecast_dbp",
    "bp_forecast_avg_dbp",
    "bp_forecast_min_dbp",
    "bp_forecast_avg_sbp",
    "bp_forecast_max_sbp",

    # Audit / future comparison support
    "cards_found",
    "status",
]


INSIGHT_ALL_HEADERS = {
    "date": "Date",

    "sleep_score": "Sleep Score",
    "sleep_sleep_duration": "Sleep: Sleep duration",
    "sleep_still_needed": "Sleep: Still needed",
    "sleep_suggestion_sleep_duration": "Today's suggestion: Sleep Duration",
    "sleep_suggestion_bedtime": "Today's suggestion: Bedtime",
    "sleep_bedtime": "Bedtime",
    "sleep_wake_up": "Wake up",
    "sleep_awake_time": "Awake time",
    "sleep_rem_time": "REM time",
    "sleep_light_time": "Light time",
    "sleep_deep_time": "Deep time",
    "sleep_asleep_time": "Asleep time",
    "sleep_efficiency": "Sleep efficiency",
    "sleep_body_movement": "Body movement",
    "sleep_hrv": "HRV",
    "sleep_max_hr": "Max HR",
    "sleep_avg_hr": "Avg HR",
    "sleep_avg_spo2": "Avg SpO2",
    "sleep_recovery": "Sleep recovery",

    "activity_score": "Activity Score",
    "activity_steps_percent": "Activity: Steps",
    "activity_time_percent": "Activity: Time",
    "activity_calories_percent": "Activity: Calories",
    "activity_duration": "Duration",
    "activity_steps": "Steps",
    "activity_calories": "Calories",
    "activity_time_progress": "Activity time progress",
    "activity_step_progress": "Activity step progress",
    "activity_cal_progress": "Activity cal progress",
    "activity_resting_cal": "Resting cal",

    "body_energy_score": "Body Energy - Score / Value",
    "body_energy_restored_summary": "Body Energy - Restored",
    "body_energy_expended_summary": "Body Energy - Expended",
    "body_energy_maximum": "Maximum",
    "body_energy_minimum": "Minimum",
    "body_energy_restored": "Restored",
    "body_energy_expended": "Expended",
    "body_energy_max_mental_stress": "Max mental stress",
    "body_energy_mean_mental_stress": "Mean mental stress",
    "body_energy_max_physical_stress": "Max physical stress",
    "body_energy_mean_physical_stress": "Mean physical stress",

    "hrv_rmssd_change": "HRV - RMSSD Change",
    "hrv_base": "HRV Base",
    "hrv_sdnn": "SDNN",
    "hrv_sdann": "SDANN",
    "hrv_rmssd": "RMSSD",
    "hrv_hfp": "HFP",
    "hrv_lfp": "LFP",
    "hrv_hf_lf": "HF/LF",
    "hrv_summary_source": "HRV Summary Source",
    "hrv_detail_source": "HRV Detail Source",

    "sleep_apnea_average": "Sleep Apnea: Average",
    "sleep_apnea_classification": "Sleep Apnea: Classification",
    "sleep_apnea_summary_odi": "Sleep Apnea: ODI",
    "sleep_apnea_summary_events_count": "Sleep Apnea: Events count",
    "sleep_apnea_odi": "ODI",
    "sleep_apnea_events_count": "Events count",
    "sleep_apnea_max_duration": "Max duration",
    "sleep_apnea_mean_duration": "Mean duration",
    "sleep_apnea_spo2": "SpO2",
    "sleep_apnea_le90_scale": ". =<90 scale",

    "heart_health_score": "Heart Health Predictions: Score",
    "heart_health_average": "Heart Health Predictions: Average",
    "heart_health_avg_hr_active_summary": "Avg HR (active) - Summary",
    "heart_health_max_hr_summary": "Max HR - Summary",
    "heart_health_rest_hr_summary": "Rest HR - Summary",
    "heart_health_avg_hr": "Avg HR",
    "heart_health_max_hr": "Max HR",
    "heart_health_rest_hr": "Rest HR",
    "heart_health_avg_hr_active": "Avg HR (active)",

    "bp_forecast_measurement_time": "BP Forecasts: Measurement time",
    "bp_forecast_sbp": "BP Forecasts: SBP",
    "bp_forecast_dbp": "BP Forecasts: DBP",
    "bp_forecast_avg_dbp": "Avg DBP",
    "bp_forecast_min_dbp": "Min DBP",
    "bp_forecast_avg_sbp": "Avg SBP",
    "bp_forecast_max_sbp": "Max SBP",

    "cards_found": "Cards found",
    "status": "Status",
}

for _index in range(1, 8):
    INSIGHT_ALL_HEADERS[f"sleep_nap_{_index}"] = f"Nap {_index}"

for _index in range(1, 9):
    INSIGHT_ALL_HEADERS[f"activity_auto_detected_{_index}"] = (
        f"Auto detected {_index}"
    )


CARD_ROW_LABELS = {
    "sleep": {
        "Sleep duration", "Still needed", "Bedtime", "Wake up",
        "Awake time", "REM time", "Light time", "Deep time",
        "Asleep time", "Asleep Time", "Sleep efficiency",
        "Body movement", "HRV", "Max HR", "Avg HR", "Avg SpO2",
        "Sleep recovery", "Nap",
    },
    "activity": {
        "Duration", "Steps", "Calories", "Activity Time progress",
        "Activity time progress", "Activity Step progress",
        "Activity step progress", "Activity Cal progress",
        "Activity cal progress", "Resting Cal", "Resting cal",
        "Auto detected",
    },
    "body_energy": {
        "Maximum", "Minimum", "Restored", "Expended",
        "Max mental stress", "Mean mental stress",
        "Max physical stress", "Mean physical stress",
    },
    "hrv": {"SDNN", "SDANN", "RMSSD", "HFP", "LFP", "HF/LF", "LF/HF"},
    "sleep_apnea": {
        "ODI", "Events count", "Event count", "Max duration",
        "Mean duration", "SpO2", "SPO2", "≤90 scale", "<=90 scale",
        "=<90 scale",
    },
    "heart_health": {
        "Avg HR", "Average HR", "Max HR", "Rest HR", "Resting HR",
        "Avg HR(active)", "Avg HR (active)", "Average HR (active)",
    },
    "bp_forecast": {
        "Measurement time", "SBP", "DBP", "Avg DBP", "Min DBP",
        "Avg SBP", "Max SBP",
    },
}

_ALL_ROW_LABEL_KEYS = {
    re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()
    for labels in CARD_ROW_LABELS.values()
    for label in labels
}

CARD_SPECS = [
    ("sleep", ("Sleep",)),
    ("activity", ("Activity",)),
    ("body_energy", ("Body Energy",)),
    ("hrv", ("HRV",)),
    ("sleep_apnea", ("Sleep Apnea", "Sleep apnea")),
    (
        "heart_health",
        (
            "Heart health predictions",
            "Heart Health Predictions",
        ),
    ),
    (
        "bp_forecast",
        (
            "BP Forecasts",
            "BP forecasts",
            "BP Forecast",
            "BP forecast",
        ),
    ),
]


# ---------------------------------------------------------------------------
# Deterministic card extraction engine
# ---------------------------------------------------------------------------

INSIGHT_ROOT_ID = "com.circul.zg29:id/insight_rv"
CARD_TITLE_CONTAINER_ID = "com.circul.zg29:id/debt_linear_title"
SLIDE_TITLE_ID = "com.circul.zg29:id/insight_slide_title"
SLIDE_VALUE_ID = "com.circul.zg29:id/insight_slide_value"

STATUS_WORDS = {
    "good", "optimal", "pay attention", "moderate", "mild", "severe",
    "excellent", "poor", "fair", "normal",
}

CARD_SPECS = {
    "sleep": {
        "aliases": ("Sleep",),
        "required": {
            "sleep_score",
            "sleep_sleep_duration",
            "sleep_still_needed",
            "sleep_suggestion_sleep_duration",
            "sleep_suggestion_bedtime",
            "sleep_bedtime",
            "sleep_wake_up",
            "sleep_awake_time",
            "sleep_rem_time",
            "sleep_light_time",
            "sleep_deep_time",
            "sleep_asleep_time",
            "sleep_efficiency",
            "sleep_body_movement",
            "sleep_hrv",
            "sleep_max_hr",
            "sleep_avg_hr",
            "sleep_avg_spo2",
            "sleep_recovery",
        },
    },
    "activity": {
        "aliases": ("Activity",),
        "required": {
            "activity_score",
            "activity_steps_percent",
            "activity_time_percent",
            "activity_calories_percent",
            "activity_duration",
            "activity_steps",
            "activity_calories",
            "activity_time_progress",
            "activity_step_progress",
            "activity_cal_progress",
            "activity_resting_cal",
        },
    },
    "body_energy": {
        "aliases": ("Body Energy",),
        "required": {
            "body_energy_score",
            "body_energy_restored_summary",
            "body_energy_expended_summary",
            "body_energy_maximum",
            "body_energy_minimum",
            "body_energy_restored",
            "body_energy_expended",
            "body_energy_max_mental_stress",
            "body_energy_mean_mental_stress",
            "body_energy_max_physical_stress",
            "body_energy_mean_physical_stress",
        },
    },
    "hrv": {
        "aliases": ("HRV",),
        "required": {
            "hrv_rmssd_change",
            "hrv_base",
            "hrv_sdnn",
            "hrv_sdann",
            "hrv_rmssd",
            "hrv_hfp",
            "hrv_lfp",
            "hrv_hf_lf",
        },
    },
    "sleep_apnea": {
        "aliases": ("Sleep Apnea", "Sleep apnea"),
        "required": {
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
        },
    },
    "heart_health": {
        "aliases": ("Heart health predictions", "Heart Health Predictions"),
        "required": {
            "heart_health_score",
            "heart_health_average",
            "heart_health_avg_hr_active_summary",
            "heart_health_max_hr_summary",
            "heart_health_rest_hr_summary",
            "heart_health_avg_hr",
            "heart_health_max_hr",
            "heart_health_rest_hr",
            "heart_health_avg_hr_active",
        },
    },
    "bp_forecast": {
        "aliases": ("BP Forecasts", "BP forecasts", "BP Forecast", "BP forecast"),
        "required": {
            "bp_forecast_measurement_time",
            "bp_forecast_sbp",
            "bp_forecast_dbp",
            "bp_forecast_avg_dbp",
            "bp_forecast_min_dbp",
            "bp_forecast_avg_sbp",
            "bp_forecast_max_sbp",
        },
    },
}


# Exact expanded-row label -> output field maps.  Only resource-id-backed
# insight_slide_title / insight_slide_value rows are accepted here.  This is
# intentional: summary text such as the large HRV "RMSSD" label is never
# allowed to populate the expanded RMSSD row.
SLEEP_DETAIL_ROWS = {
    "still needed": "sleep_still_needed",
    "still needed time": "sleep_still_needed",
    "sleep still needed": "sleep_still_needed",
    "bedtime": "sleep_bedtime",
    "wake up": "sleep_wake_up",
    "awake time": "sleep_awake_time",
    "rem time": "sleep_rem_time",
    "light time": "sleep_light_time",
    "deep time": "sleep_deep_time",
    "asleep time": "sleep_asleep_time",
    "sleep efficiency": "sleep_efficiency",
    "body movement": "sleep_body_movement",
    "hrv": "sleep_hrv",
    "max hr": "sleep_max_hr",
    "avg hr": "sleep_avg_hr",
    "avg spo2": "sleep_avg_spo2",
    "sleep recovery": "sleep_recovery",
}

ACTIVITY_DETAIL_ROWS = {
    "activity time progress": "activity_time_progress",
    "activity step progress": "activity_step_progress",
    "activity steps progress": "activity_step_progress",
    "activity cal progress": "activity_cal_progress",
    "activity calorie progress": "activity_cal_progress",
    "activity calories progress": "activity_cal_progress",
    "resting cal": "activity_resting_cal",
    "resting calories": "activity_resting_cal",
}

BODY_ENERGY_DETAIL_ROWS = {
    "maximum": "body_energy_maximum",
    "minimum": "body_energy_minimum",
    "restored": "body_energy_restored",
    "expended": "body_energy_expended",
    "max mental stress": "body_energy_max_mental_stress",
    "mean mental stress": "body_energy_mean_mental_stress",
    "max physical stress": "body_energy_max_physical_stress",
    "mean physical stress": "body_energy_mean_physical_stress",
}

HRV_DETAIL_ROWS = {
    "sdnn": "hrv_sdnn",
    "sdann": "hrv_sdann",
    "rmssd": "hrv_rmssd",
    "hfp": "hrv_hfp",
    "lfp": "hrv_lfp",
    "hf lf": "hrv_hf_lf",
    "lf hf": "hrv_hf_lf",
}

SLEEP_APNEA_DETAIL_ROWS = {
    "odi": "sleep_apnea_odi",
    "events count": "sleep_apnea_events_count",
    "event count": "sleep_apnea_events_count",
    "max duration": "sleep_apnea_max_duration",
    "maximum duration": "sleep_apnea_max_duration",
    "mean duration": "sleep_apnea_mean_duration",
    "average duration": "sleep_apnea_mean_duration",
    "spo2": "sleep_apnea_spo2",
    "90 scale": "sleep_apnea_le90_scale",
}

HEART_HEALTH_DETAIL_ROWS = {
    "avg hr": "heart_health_avg_hr",
    "average hr": "heart_health_avg_hr",
    "max hr": "heart_health_max_hr",
    "maximum hr": "heart_health_max_hr",
    "rest hr": "heart_health_rest_hr",
    "resting hr": "heart_health_rest_hr",
    "avg hr active": "heart_health_avg_hr_active",
    "average hr active": "heart_health_avg_hr_active",
}

BP_DETAIL_ROWS = {
    "avg dbp": "bp_forecast_avg_dbp",
    "average dbp": "bp_forecast_avg_dbp",
    "min dbp": "bp_forecast_min_dbp",
    "minimum dbp": "bp_forecast_min_dbp",
    "avg sbp": "bp_forecast_avg_sbp",
    "average sbp": "bp_forecast_avg_sbp",
    "max sbp": "bp_forecast_max_sbp",
    "maximum sbp": "bp_forecast_max_sbp",
}


def _norm(value):
    value = normalize_insight_raw_value(value)
    if value is None:
        return None
    return str(value).strip()


def _key(value):
    if value is None:
        return ""
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def _parse_bounds(bounds_text):
    match = re.fullmatch(
        r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",
        str(bounds_text or "").strip(),
    )
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    if x2 <= x1 or y2 <= y1:
        return None
    return {
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "width": x2 - x1,
        "height": y2 - y1,
        "center_x": (x1 + x2) // 2,
        "center_y": (y1 + y2) // 2,
    }


def _parse_root(driver):
    try:
        return ET.fromstring(driver.page_source)
    except Exception:
        return None


def _parent_map(root):
    if root is None:
        return {}
    return {
        child: parent
        for parent in root.iter()
        for child in parent
    }


def _raw_text(node):
    if node is None:
        return ""
    return str(node.attrib.get("text", "") or "").strip()


def _rid(node):
    if node is None:
        return ""
    return str(node.attrib.get("resource-id", "") or "")


def _is_insight(driver):
    try:
        return bool(driver.find_elements("id", INSIGHT_ROOT_ID))
    except Exception:
        try:
            return INSIGHT_ROOT_ID in driver.page_source
        except Exception:
            return False


def _top_card_for_node(node, parents):
    current = node
    fallback = None

    while current is not None:
        if (
            current.tag == "android.widget.FrameLayout"
            and current.attrib.get("clickable") == "true"
        ):
            fallback = current
            parent = parents.get(current)
            if parent is not None and _rid(parent) == INSIGHT_ROOT_ID:
                return current
        current = parents.get(current)

    return fallback


def _is_header_node(node, card, parents):
    if _rid(node) == SLIDE_TITLE_ID:
        return False

    current = parents.get(node)
    while current is not None and current is not card:
        if _rid(current) == CARD_TITLE_CONTAINER_ID:
            return True
        current = parents.get(current)
    return False


def _find_visible_card_in_root(root, aliases):
    if root is None:
        return None

    aliases_key = {_key(alias) for alias in aliases}
    parents = _parent_map(root)

    for node in root.iter():
        if _key(_raw_text(node)) not in aliases_key:
            continue
        card = _top_card_for_node(node, parents)
        if card is None:
            continue
        if _is_header_node(node, card, parents):
            return {
                "title": _raw_text(node),
                "title_node": node,
                "title_bounds": _parse_bounds(node.attrib.get("bounds")),
                "card": card,
                "card_bounds": _parse_bounds(card.attrib.get("bounds")),
                "parents": parents,
            }

    return None


def _find_visible_card(driver, aliases):
    return _find_visible_card_in_root(_parse_root(driver), aliases)


def _locate_card(driver, aliases, max_scrolls=36):
    """Locate and position one real Insight card header in a useful viewport."""

    scroll_insight_to_top(driver)
    time.sleep(0.45)

    for _ in range(max_scrolls + 1):
        found = _find_visible_card(driver, aliases)
        if found:
            # Prefer the title in the upper/middle part of the viewport so the
            # card-local More button can be exposed with only small moves.
            for _ in range(8):
                bounds = found.get("title_bounds")
                if not bounds or bounds["center_y"] <= 760:
                    break
                if not scroll_insight_once(driver, direction="down", percent=0.12):
                    break
                time.sleep(0.25)
                refreshed = _find_visible_card(driver, aliases)
                if refreshed:
                    found = refreshed
                else:
                    break
            return found

        if not scroll_insight_once(driver, direction="down", percent=0.25):
            break
        time.sleep(0.25)

    return None


def _node_has_ancestor_rid(node, parents, blocked_rids, stop_node=None):
    current = parents.get(node)
    while current is not None and current is not stop_node:
        if _rid(current) in blocked_rids:
            return True
        current = parents.get(current)
    return False


def _card_text_nodes(card):
    result = []
    for node in card.iter():
        raw = _raw_text(node)
        if not raw or raw in {"More", "Collapse"}:
            continue
        result.append(
            {
                "node": node,
                "raw": raw,
                "value": _norm(raw),
                "key": _key(raw),
                "rid": _rid(node),
                "bounds": _parse_bounds(node.attrib.get("bounds")),
            }
        )
    return result


def _resource_nodes(card, short_id):
    full = (
        short_id
        if short_id.startswith("com.circul.zg29:id/")
        else "com.circul.zg29:id/" + short_id
    )
    return [node for node in card.iter() if _rid(node) == full]


def _resource_value(card, *short_ids):
    for short_id in short_ids:
        nodes = _resource_nodes(card, short_id)
        for node in nodes:
            raw = _raw_text(node)
            if raw:
                return raw
    return None


def _resource_exists(card, *short_ids):
    return any(_resource_nodes(card, short_id) for short_id in short_ids)


def _nearest_local_value(card, label_aliases, exclude_ancestor_rids=()):
    """Read a summary label/value pair using local geometry, not global guessing."""

    wanted = {_key(alias) for alias in label_aliases}
    parents = _parent_map(card)
    blocked = set(exclude_ancestor_rids)

    for label in card.iter():
        if _key(_raw_text(label)) not in wanted:
            continue
        if _rid(label) == SLIDE_TITLE_ID:
            continue
        if blocked and _node_has_ancestor_rid(label, parents, blocked, stop_node=card):
            continue

        label_bounds = _parse_bounds(label.attrib.get("bounds"))
        current = parents.get(label)

        for _ in range(4):
            if current is None:
                break

            candidates = []
            for node in current.iter():
                if node is label:
                    continue
                raw = _raw_text(node)
                if not raw or raw in {"More", "Collapse"}:
                    continue
                if _key(raw) in wanted:
                    continue
                if _rid(node) == SLIDE_TITLE_ID:
                    continue

                bounds = _parse_bounds(node.attrib.get("bounds"))
                score = 0
                if label_bounds and bounds:
                    dy = abs(bounds["center_y"] - label_bounds["center_y"])
                    dx = abs(bounds["center_x"] - label_bounds["center_x"])
                    # Summary values are either to the right or directly below.
                    if bounds["center_x"] > label_bounds["center_x"]:
                        score += 5000
                    if bounds["center_y"] >= label_bounds["center_y"]:
                        score += 2500
                    score -= dy * 8 + dx
                candidates.append((score, raw))

            if candidates:
                candidates.sort(reverse=True)
                best = candidates[0][1]
                # Do not return another semantic label as a value.
                if _key(best) not in {
                    "today s suggestion", "sleep duration", "still needed",
                    "bedtime", "wake up", "awake time", "rem time",
                    "light time", "deep time", "asleep time",
                    "sleep efficiency", "body movement", "hrv", "max hr",
                    "avg hr", "avg spo2", "sleep recovery", "duration",
                    "steps", "calories", "restored", "expended", "maximum",
                    "minimum", "odi", "events count", "max duration",
                    "mean duration", "spo2", "avg hr active", "rest hr",
                    "sbp", "dbp", "avg dbp", "min dbp", "avg sbp", "max sbp",
                }:
                    return best

            current = parents.get(current)
            if current is card:
                break

    return None


def _status_score(card, value_ids=(), status_ids=()):
    value = _resource_value(card, *value_ids) if value_ids else None
    status = _resource_value(card, *status_ids) if status_ids else None
    if value and status:
        return f"{value} {status}".strip()
    if value or status:
        return value or status

    texts = _card_text_nodes(card)
    status_nodes = [item for item in texts if item["key"] in STATUS_WORDS]
    numeric_nodes = [
        item
        for item in texts
        if re.fullmatch(r"\d{1,3}(?:\.\d+)?", item["raw"])
    ]

    best = None
    for status_item in status_nodes:
        sb = status_item["bounds"]
        for number_item in numeric_nodes:
            nb = number_item["bounds"]
            if sb and nb:
                score = -abs(sb["center_y"] - nb["center_y"]) * 8
                score -= abs(sb["center_x"] - nb["center_x"])
                # Score/status live in the same right-hand summary block.
                if abs(sb["center_x"] - nb["center_x"]) < 260:
                    score += 5000
            else:
                score = 0
            if best is None or score > best[0]:
                best = (score, number_item["raw"], status_item["raw"])

    if best:
        return f"{best[1]} {best[2]}".strip()
    return None


def _first_card_text(card, pattern):
    regex = re.compile(pattern, re.IGNORECASE)
    for item in _card_text_nodes(card):
        if regex.search(item["raw"]):
            return item["raw"]
    return None


def _local_control_bounds(card_info, control_text):
    card = card_info.get("card") if card_info else None
    if card is None:
        return None

    wanted = _key(control_text)
    parents = _parent_map(card)

    for node in card.iter():
        if _key(_raw_text(node)) != wanted:
            continue

        current = node
        while current is not None:
            bounds = _parse_bounds(current.attrib.get("bounds"))
            if current.attrib.get("clickable") == "true" and bounds:
                return bounds
            if current is card:
                break
            current = parents.get(current)

        bounds = _parse_bounds(node.attrib.get("bounds"))
        if bounds:
            return bounds

    return None


def _visible_control_bounds(driver, control_text):
    root = _parse_root(driver)
    if root is None:
        return None
    parents = _parent_map(root)
    wanted = _key(control_text)

    for node in root.iter():
        if _key(_raw_text(node)) != wanted:
            continue
        current = node
        while current is not None:
            bounds = _parse_bounds(current.attrib.get("bounds"))
            if current.attrib.get("clickable") == "true" and bounds:
                return bounds
            current = parents.get(current)
        bounds = _parse_bounds(node.attrib.get("bounds"))
        if bounds:
            return bounds
    return None


def _tap_bounds(driver, bounds):
    if not bounds:
        return False
    try:
        driver.execute_script(
            "mobile: clickGesture",
            {"x": bounds["center_x"], "y": bounds["center_y"]},
        )
        return True
    except Exception:
        return False


def _visible_expected_slide_count(driver, label_map):
    root = _parse_root(driver)
    if root is None:
        return 0
    wanted = set(label_map)
    found = set()
    for node in root.iter():
        if _rid(node) != SLIDE_TITLE_ID:
            continue
        label = _key(_raw_text(node))
        if label in wanted:
            found.add(label)
    return len(found)


def _expand_located_card(driver, aliases, label_map):
    """Click this card's own More.  Do not require Collapse as sole proof."""

    for _ in range(12):
        card_info = _find_visible_card(driver, aliases)

        if card_info:
            # Already expanded: multiple deterministic detail rows are stronger
            # evidence than a possibly off-screen Collapse control.
            collapse = _local_control_bounds(card_info, "Collapse")
            if collapse:
                return True

            visible_detail_count = _visible_expected_slide_count(driver, label_map)
            if visible_detail_count >= min(2, max(1, len(label_map))):
                return True

            more = _local_control_bounds(card_info, "More")
            if more:
                before = ""
                try:
                    before = driver.page_source
                except Exception:
                    pass

                if not _tap_bounds(driver, more):
                    return False

                time.sleep(1.0)

                if not _is_insight(driver):
                    # Insight All is a same-feed snapshot.  If this control ever
                    # navigates to a child page, recover rather than contaminating
                    # the next card.
                    try:
                        driver.back()
                        time.sleep(0.8)
                    except Exception:
                        pass
                    return False

                if _visible_expected_slide_count(driver, label_map) > 0:
                    return True

                if _visible_control_bounds(driver, "Collapse"):
                    return True

                try:
                    after = driver.page_source
                except Exception:
                    after = ""

                # Expansion can succeed while all detail rows are still below the
                # viewport.  A stable Insight page plus a hierarchy change is
                # sufficient to proceed into deterministic row scanning.
                if before and after and before != after:
                    return True

        if not scroll_insight_once(driver, direction="down", percent=0.13):
            break
        time.sleep(0.25)

    return False


def _slide_rows_from_root(root):
    """Return exact expanded row label/value pairs exposed in one viewport."""

    if root is None:
        return []

    parents = _parent_map(root)
    rows = []

    for title_node in root.iter():
        if _rid(title_node) != SLIDE_TITLE_ID:
            continue

        raw_label = _raw_text(title_node)
        if not raw_label:
            continue

        parent = parents.get(title_node)
        if parent is None:
            continue

        value_node = None
        for child in parent.iter():
            if _rid(child) == SLIDE_VALUE_ID:
                value_node = child
                break

        raw_value = _raw_text(value_node) if value_node is not None else ""
        rows.append((raw_label, raw_value))

    return rows


def _set_field(record, audit, field, raw_value, observed=True):
    if observed:
        audit["observed"].add(field)

    value = _norm(raw_value)
    if value is not None:
        record[field] = value
        audit["valued"].add(field)


def _set_derived(record, audit, field, value):
    if value is None:
        return
    audit["observed"].add(field)
    value = _norm(value)
    if value is not None:
        record[field] = value
        audit["valued"].add(field)
        audit["derived"].add(field)


def _collect_detail_rows(driver, record, audit, label_map, repeated=None, max_scrolls=28):
    """Collect only card-specific insight_slide_title/value rows."""

    repeated = repeated or {}
    repeat_buckets = {name: [] for name in repeated.values()}
    required_detail_fields = set(label_map.values())
    stagnant = 0
    previous_source = None

    for _ in range(max_scrolls + 1):
        try:
            source = driver.page_source
        except Exception:
            source = ""
        root = None
        try:
            root = ET.fromstring(source) if source else None
        except Exception:
            root = None

        for raw_label, raw_value in _slide_rows_from_root(root):
            label_key = _key(raw_label)

            if label_key in label_map:
                field = label_map[label_key]
                _set_field(record, audit, field, raw_value, observed=True)

            if label_key in repeated:
                bucket_name = repeated[label_key]
                value = _norm(raw_value)
                if value is not None and value not in repeat_buckets[bucket_name]:
                    repeat_buckets[bucket_name].append(value)

        # Naps sometimes use dedicated resource IDs rather than slide rows.
        if "sleep_nap" in repeat_buckets and root is not None:
            for node in root.iter():
                if _rid(node).endswith("/nap_time"):
                    value = _norm(_raw_text(node))
                    if value and value not in repeat_buckets["sleep_nap"]:
                        repeat_buckets["sleep_nap"].append(value)

        if required_detail_fields and required_detail_fields <= audit["observed"]:
            break

        # Collapse is a valid end-of-card marker only after at least one target
        # detail field has been observed.  This prevents a Collapse belonging to
        # another card from ending the scan prematurely.
        if (
            required_detail_fields & audit["observed"]
            and _visible_control_bounds(driver, "Collapse")
        ):
            # Do one final merge on this viewport, then stop.
            break

        if source and source == previous_source:
            stagnant += 1
        else:
            stagnant = 0
        previous_source = source

        if stagnant >= 2:
            break

        if not scroll_insight_once(driver, direction="down", percent=0.18):
            break
        time.sleep(0.28)

    return repeat_buckets


def _collapse_current_expanded_card(driver):
    bounds = _visible_control_bounds(driver, "Collapse")
    if bounds and _tap_bounds(driver, bounds):
        time.sleep(0.55)
        return True
    return False


def _new_audit(canonical_name):
    return {
        "name": canonical_name,
        "found": False,
        "expanded": False,
        "observed": set(),
        "valued": set(),
        "derived": set(),
        "title": None,
    }


def _print_card_audit(audit):
    spec = CARD_SPECS[audit["name"]]
    required = spec["required"]
    observed_required = required & audit["observed"]
    missing = sorted(required - audit["observed"])
    print(
        f"Insight All [{audit['name']}]: "
        f"{len(observed_required)}/{len(required)} required fields observed; "
        f"{len(audit['valued'])} values; expanded={audit['expanded']}."
    )
    if missing:
        print("  missing: " + ", ".join(missing))


# ---------------------------------------------------------------------------
# Card-specific summary readers
# ---------------------------------------------------------------------------


def _read_sleep_summary(card, record, audit):
    score = _status_score(
        card,
        value_ids=("insight_sleep_score",),
        status_ids=("insight_sleep_score_tv",),
    )
    if score is not None:
        _set_field(record, audit, "sleep_score", score)

    # Top-left summary.  Exclude Today's suggestion so its duplicate
    # "Sleep duration" label cannot contaminate this field.
    sleep_duration = _nearest_local_value(
        card,
        ("Sleep duration",),
        exclude_ancestor_rids={"com.circul.zg29:id/insight_sleep_recommendation_linear"},
    )
    if sleep_duration is not None:
        _set_field(record, audit, "sleep_sleep_duration", sleep_duration)

    still_needed = _nearest_local_value(card, ("Still needed", "Still Needed"))
    if still_needed is not None:
        _set_field(record, audit, "sleep_still_needed", still_needed)

    suggestion_duration = _resource_value(card, "insight_sleep_duration")
    if suggestion_duration is not None or _resource_exists(card, "insight_sleep_duration"):
        _set_field(
            record,
            audit,
            "sleep_suggestion_sleep_duration",
            suggestion_duration,
            observed=True,
        )

    suggestion_bedtime = _resource_value(card, "insight_sleep_bed_time")
    if suggestion_bedtime is not None or _resource_exists(card, "insight_sleep_bed_time"):
        _set_field(
            record,
            audit,
            "sleep_suggestion_bedtime",
            suggestion_bedtime,
            observed=True,
        )


def _read_activity_summary(card, record, audit):
    score = _status_score(
        card,
        value_ids=("insight_activity_score",),
        status_ids=("insight_activity_score_tv",),
    )
    if score is not None:
        _set_field(record, audit, "activity_score", score)

    resource_map = {
        "activity_duration": "goal_duration",
        "activity_steps": "goal_step",
        "activity_calories": "goal_burn",
    }
    for field, resource_id in resource_map.items():
        raw = _resource_value(card, resource_id)
        if raw is not None or _resource_exists(card, resource_id):
            _set_field(record, audit, field, raw, observed=True)


def _read_body_energy_summary(card, record, audit):
    resource_map = {
        "body_energy_score": ("insight_energy_current",),
        "body_energy_restored_summary": ("insight_energy_restored",),
        "body_energy_expended_summary": ("insight_energy_expended",),
    }
    for field, resource_ids in resource_map.items():
        raw = _resource_value(card, *resource_ids)
        if raw is not None or _resource_exists(card, *resource_ids):
            _set_field(record, audit, field, raw, observed=True)


def _read_hrv_summary(card, record, audit):
    signed = _first_card_text(card, r"^[+-]\s*\d+(?:\.\d+)?\s*ms$")
    if signed is not None:
        _set_field(record, audit, "hrv_rmssd_change", signed.replace(" ", ""))

    base = _first_card_text(card, r"^\s*BASE\s*[-+]?\d+(?:\.\d+)?\s*ms\s*$")
    if base is not None:
        _set_field(record, audit, "hrv_base", base)


def _read_sleep_apnea_summary(card, record, audit):
    average = _first_card_text(card, r"^\s*Avg\s*[-+]?\d+(?:\.\d+)?\s*$")
    if average is not None:
        _set_field(record, audit, "sleep_apnea_average", average)

    for item in _card_text_nodes(card):
        if item["key"] in {"normal", "mild", "moderate", "severe"}:
            _set_field(record, audit, "sleep_apnea_classification", item["raw"])
            break

    # Summary ODI / Events are top summary labels.  On CIRCUL they equal the
    # expanded rows; direct summary pairing is attempted first and the detail
    # values are used as deterministic fallbacks after expansion.
    raw = _nearest_local_value(card, ("ODI",))
    if raw is not None:
        _set_field(record, audit, "sleep_apnea_summary_odi", raw)

    raw = _nearest_local_value(card, ("Events count", "Event count"))
    if raw is not None:
        _set_field(record, audit, "sleep_apnea_summary_events_count", raw)


def _read_heart_health_summary(card, record, audit):
    score = _status_score(
        card,
        value_ids=("insight_health_score", "insight_heart_score", "health_score"),
        status_ids=("insight_health_score_tv", "insight_heart_score_tv"),
    )
    if score is not None:
        _set_field(record, audit, "heart_health_score", score)

    average = _first_card_text(card, r"^\s*Avg\s*[-+]?\d+(?:\.\d+)?\s*$")
    if average is not None:
        _set_field(record, audit, "heart_health_average", average)

    summary_map = {
        "heart_health_avg_hr_active_summary": ("Avg HR(active)", "Avg HR (active)", "Average HR (active)"),
        "heart_health_max_hr_summary": ("Max HR", "Maximum HR"),
        "heart_health_rest_hr_summary": ("Rest HR", "Resting HR"),
    }
    for field, aliases in summary_map.items():
        raw = _nearest_local_value(card, aliases)
        if raw is not None:
            _set_field(record, audit, field, raw)


def _read_bp_summary(card, record, audit):
    measurement = _first_card_text(
        card,
        r"Measurement\s*time\s*:?\s*\d{2}/\d{2}\s*\d{2}:\d{2}",
    )
    if measurement is not None:
        match = re.search(
            r"Measurement\s*time\s*:?\s*(\d{2}/\d{2}\s*\d{2}:\d{2})",
            measurement,
            re.IGNORECASE,
        )
        _set_field(
            record,
            audit,
            "bp_forecast_measurement_time",
            match.group(1) if match else measurement,
        )

    for field, aliases in (
        ("bp_forecast_sbp", ("SBP",)),
        ("bp_forecast_dbp", ("DBP",)),
    ):
        raw = _nearest_local_value(card, aliases)
        if raw is not None:
            _set_field(record, audit, field, raw)


# ---------------------------------------------------------------------------
# Seven deterministic card extractors
# ---------------------------------------------------------------------------


def _prepare_card(driver, canonical_name, record, audit, summary_reader):
    aliases = CARD_SPECS[canonical_name]["aliases"]
    card_info = _locate_card(driver, aliases)

    if not card_info:
        print(f"Insight All [{canonical_name}]: card not present.")
        return None

    audit["found"] = True
    audit["title"] = card_info["title"]
    summary_reader(card_info["card"], record, audit)
    return card_info


def extract_sleep_card(driver, record):
    audit = _new_audit("sleep")
    info = _prepare_card(driver, "sleep", record, audit, _read_sleep_summary)
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["sleep"]["aliases"],
        SLEEP_DETAIL_ROWS,
    )

    if audit["expanded"]:
        repeated = _collect_detail_rows(
            driver,
            record,
            audit,
            SLEEP_DETAIL_ROWS,
            repeated={"nap": "sleep_nap"},
        )
        naps = repeated.get("sleep_nap", [])
        for index in range(1, 8):
            if index <= len(naps):
                field = f"sleep_nap_{index}"
                _set_field(record, audit, field, naps[index - 1])

        # In the observed CIRCUL UI, top-level Sleep duration and expanded
        # Asleep Time represent the same duration.  Use the expanded value only
        # when the top chart's text is not exposed through accessibility.
        if record.get("sleep_sleep_duration") is None and record.get("sleep_asleep_time"):
            _set_derived(
                record,
                audit,
                "sleep_sleep_duration",
                record["sleep_asleep_time"],
            )

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_activity_card(driver, record):
    audit = _new_audit("activity")
    info = _prepare_card(driver, "activity", record, audit, _read_activity_summary)
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["activity"]["aliases"],
        ACTIVITY_DETAIL_ROWS,
    )

    if audit["expanded"]:
        repeated = _collect_detail_rows(
            driver,
            record,
            audit,
            ACTIVITY_DETAIL_ROWS,
            repeated={"auto detected": "activity_auto"},
        )
        autos = repeated.get("activity_auto", [])
        for index in range(1, 9):
            if index <= len(autos):
                field = f"activity_auto_detected_{index}"
                _set_field(record, audit, field, autos[index - 1])

        # Radar percentages and expanded progress rows are the same three
        # percentages in CIRCUL.  This avoids trying to OCR a canvas/radar chart.
        if record.get("activity_time_progress") is not None:
            _set_derived(
                record, audit, "activity_time_percent", record["activity_time_progress"]
            )
        if record.get("activity_step_progress") is not None:
            _set_derived(
                record, audit, "activity_steps_percent", record["activity_step_progress"]
            )
        if record.get("activity_cal_progress") is not None:
            _set_derived(
                record,
                audit,
                "activity_calories_percent",
                record["activity_cal_progress"],
            )

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_body_energy_card(driver, record):
    audit = _new_audit("body_energy")
    info = _prepare_card(
        driver, "body_energy", record, audit, _read_body_energy_summary
    )
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["body_energy"]["aliases"],
        BODY_ENERGY_DETAIL_ROWS,
    )

    if audit["expanded"]:
        _collect_detail_rows(driver, record, audit, BODY_ENERGY_DETAIL_ROWS)

        # Summary Restored/Expended duplicate the expanded rows.  Use those
        # exact displayed values if their summary resource nodes are clipped.
        if record.get("body_energy_restored_summary") is None and record.get("body_energy_restored") is not None:
            _set_derived(
                record,
                audit,
                "body_energy_restored_summary",
                record["body_energy_restored"],
            )
        if record.get("body_energy_expended_summary") is None and record.get("body_energy_expended") is not None:
            _set_derived(
                record,
                audit,
                "body_energy_expended_summary",
                record["body_energy_expended"],
            )

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_hrv_card(driver, record):
    audit = _new_audit("hrv")
    info = _prepare_card(driver, "hrv", record, audit, _read_hrv_summary)
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["hrv"]["aliases"],
        HRV_DETAIL_ROWS,
    )

    if audit["expanded"]:
        _collect_detail_rows(driver, record, audit, HRV_DETAIL_ROWS)

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_sleep_apnea_card(driver, record):
    audit = _new_audit("sleep_apnea")
    info = _prepare_card(
        driver, "sleep_apnea", record, audit, _read_sleep_apnea_summary
    )
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["sleep_apnea"]["aliases"],
        SLEEP_APNEA_DETAIL_ROWS,
    )

    if audit["expanded"]:
        _collect_detail_rows(driver, record, audit, SLEEP_APNEA_DETAIL_ROWS)

        if record.get("sleep_apnea_summary_odi") is None and (
            "sleep_apnea_odi" in audit["observed"]
        ):
            _set_derived(
                record,
                audit,
                "sleep_apnea_summary_odi",
                record.get("sleep_apnea_odi"),
            )
        if record.get("sleep_apnea_summary_events_count") is None and (
            "sleep_apnea_events_count" in audit["observed"]
        ):
            _set_derived(
                record,
                audit,
                "sleep_apnea_summary_events_count",
                record.get("sleep_apnea_events_count"),
            )

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_heart_health_card(driver, record):
    audit = _new_audit("heart_health")
    info = _prepare_card(
        driver, "heart_health", record, audit, _read_heart_health_summary
    )
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["heart_health"]["aliases"],
        HEART_HEALTH_DETAIL_ROWS,
    )

    if audit["expanded"]:
        _collect_detail_rows(driver, record, audit, HEART_HEALTH_DETAIL_ROWS)

        # Summary HR values are duplicated by the expanded rows in CIRCUL.
        fallbacks = (
            ("heart_health_avg_hr_active_summary", "heart_health_avg_hr_active"),
            ("heart_health_max_hr_summary", "heart_health_max_hr"),
            ("heart_health_rest_hr_summary", "heart_health_rest_hr"),
        )
        for summary_field, detail_field in fallbacks:
            if record.get(summary_field) is None and detail_field in audit["observed"]:
                _set_derived(record, audit, summary_field, record.get(detail_field))

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


def extract_bp_forecast_card(driver, record):
    audit = _new_audit("bp_forecast")
    info = _prepare_card(driver, "bp_forecast", record, audit, _read_bp_summary)
    if not info:
        return audit

    audit["expanded"] = _expand_located_card(
        driver,
        CARD_SPECS["bp_forecast"]["aliases"],
        BP_DETAIL_ROWS,
    )

    if audit["expanded"]:
        _collect_detail_rows(driver, record, audit, BP_DETAIL_ROWS)

    _collapse_current_expanded_card(driver)
    _print_card_audit(audit)
    return audit


CARD_EXTRACTORS = (
    ("sleep", extract_sleep_card),
    ("activity", extract_activity_card),
    ("body_energy", extract_body_energy_card),
    ("hrv", extract_hrv_card),
    ("sleep_apnea", extract_sleep_apnea_card),
    ("heart_health", extract_heart_health_card),
    ("bp_forecast", extract_bp_forecast_card),
)


# ---------------------------------------------------------------------------
# Public phase API
# ---------------------------------------------------------------------------


def _new_record(target_date):
    record = {field: None for field in INSIGHT_ALL_FIELDS}
    record["date"] = target_date.isoformat()
    return record


def _overall_status(record, audits):
    found = [name for name, audit in audits.items() if audit.get("found")]
    record["cards_found"] = ", ".join(found) or None

    if not found:
        return "No Data"

    all_complete = True
    for canonical_name, _ in CARD_EXTRACTORS:
        audit = audits.get(canonical_name)
        spec = CARD_SPECS[canonical_name]
        if not audit or not audit.get("found"):
            all_complete = False
            continue
        if not spec["required"] <= audit["observed"]:
            all_complete = False

    return "Extracted" if all_complete else "Partial"


def extract_insight_all_current_date(driver, target_date):
    print("\n" + "=" * 60)
    print(f"PROCESSING INSIGHT ALL DATE: {target_date.isoformat()}")
    print("=" * 60)

    record = _new_record(target_date)
    audits = {}

    for canonical_name, extractor in CARD_EXTRACTORS:
        try:
            # A deterministic Insight state before every independent card keeps
            # one card's scroll/collapse state from contaminating the next.
            open_insight(driver)
            time.sleep(0.35)
            audits[canonical_name] = extractor(driver, record)
        except Exception as error:
            print(
                f"INSIGHT ALL CARD ERROR [{canonical_name}]: "
                f"{type(error).__name__}: {error}"
            )
            audits[canonical_name] = _new_audit(canonical_name)

        try:
            open_insight(driver)
        except Exception:
            pass

    record["status"] = _overall_status(record, audits)

    print("\nInsight All snapshot:")
    print(f"  date: {record['date']}")
    print(f"  cards_found: {record['cards_found']}")
    print(f"  status: {record['status']}")

    return record


def extract_all_insight_all_records(driver, wait):
    """Collect one deterministic all-Insight snapshot per requested date."""

    records = []

    print("\n")
    print("#" * 70)
    print("STARTING INSIGHT ALL EXTRACTION PHASE")
    print("#" * 70)

    open_insight(driver)

    try:
        for target_date in date_range(START_DATE, END_DATE):
            scroll_insight_to_top(driver)
            time.sleep(0.5)

            open_calendar(driver, wait)
            select_date(driver, wait, target_date)
            time.sleep(1.5)

            try:
                record = extract_insight_all_current_date(driver, target_date)
            except Exception as error:
                print(
                    "INSIGHT ALL DATE ERROR:",
                    type(error).__name__,
                    error,
                )
                record = _new_record(target_date)
                record["status"] = (
                    "Insight All failed: " + type(error).__name__
                )

                try:
                    driver.save_screenshot(
                        f"debug_insight_all_{target_date.isoformat()}.png"
                    )
                    with open(
                        f"debug_insight_all_{target_date.isoformat()}.xml",
                        "w",
                        encoding="utf-8",
                    ) as file:
                        file.write(driver.page_source)
                except Exception:
                    pass

            records.append(record)

            try:
                open_insight(driver)
            except Exception:
                pass

    finally:
        try:
            open_home(driver)
        except Exception as error:
            print(
                "WARNING: Could not return to Home from Insight All:",
                error,
            )

    return records
