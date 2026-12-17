"""Shared field schemas for extraction and Excel export.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

ACTIVITY_TEMPLATE_FIELDS = [
    "date",

    # Activity
    "activity_burn",
    "total_steps",
    "activity_time",

    # Activity Data
    "activity_data_total_steps",
    "activity_data_activity_burn",
    "walking_distance",
    "total_burn",
    "activity_data_activity_time",
    "average_heart_rate",

    # Activity Intensity
    "intensity_high",
    "intensity_low",
    "intensity_activity_time",

    # Steps
    "steps_max",
    "steps_lowest",
    "steps",

    # Heart Rate
    "heart_rate_average",
    "heart_rate_max",
    "heart_rate_lowest"
]


WORKOUT_SUMMARY_FIELDS = [
    "date",
    "workout_index",
    "type",
    "time_range",
    "workout_time",
    "activity_burn",
    "total_steps",
    "avg_hr"
]


WORKOUT_DETAIL_FIELDS = [
    "date_time",
    "total_workout_time",
    "average_hr",
    "activity_burn",
    "max_hr",
    "steps",
    "cadence",
    "hr_avg",
    "hr_max",
    "hr_lowest",
    "steps_max",
    "steps_lowest",
    "steps_total",
    "intensity_high",
    "intensity_low",
    "intensity_activity"
]


NAP_DETAIL_FIELDS = [
    "date",
    "nap_time_range",
    "time_asleep",
    "sleep_period",
    "tracking_time",
    "awake_duration",
    "rem_duration",
    "light_duration",
    "deep_duration",
    "hr_avg",
    "hr_max",
    "hr_lowest",
    "resp_avg",
    "resp_max",
    "resp_lowest",
    "skin_temp_avg",
    "skin_temp_max",
    "skin_temp_lowest"
]


BODY_ENERGY_FIELDS = [
    "date",
    "body_energy",
    "maximum",
    "minimum",
    "restored",
    "expended",
    "max_mental_stress",
    "mean_mental_stress",
    "max_physical_stress",
    "mean_physical_stress"
]


HEART_HEALTH_FIELDS = [
    "date",

    # Overall Heart Health score
    "score_number",

    # Current-day heart rate summary
    "heart_rate_average",
    "heart_rate_max",
    "heart_rate_lowest",

    # Score trend
    "score_average",
    "score_today",
    "score_diff",

    # SDNN trend
    "sdnn_average",
    "sdnn_today",
    "sdnn_diff",

    # Average HR trend
    "average_hr_average",
    "average_hr_today",
    "average_hr_diff"
]


SLEEP_TEMPLATE_FIELDS = [
    "date",

    # Basic metrics
    "sdnn",
    "odi",
    "summary_avg_hr",
    "avg_spo2",

    # Sleep Debt
    "sleep_duration_time",
    "still_needed_time",

    # Time Ranges
    "sleep_apnea_time_range",
    "nap_time_range",

    # Sleep Stages
    "time_asleep",
    "awake_duration",
    "rem_duration",
    "light_duration",
    "deep_duration",
    "awake_percent",
    "rem_percent",
    "light_percent",
    "deep_percent",

    # SpO2 Trend
    "spo2_lt95_time",
    "spo2_lt90_time",
    "spo2_lt85_time",
    "spo2_lt80_time",
    "spo2_lt70_time",
    "spo2_lt60_time",
    "spo2_lt95_percent",
    "spo2_lt90_percent",
    "spo2_lt85_percent",
    "spo2_lt80_percent",
    "spo2_lt70_percent",
    "spo2_lt60_percent",
    "spo2_below_90_total_duration",

    # ODI Event Statistics
    "odi_lt95_frequency",
    "odi_lt90_frequency",
    "odi_lt85_frequency",
    "odi_lt80_frequency",
    "odi_lt70_frequency",
    "odi_lt60_frequency",
    "odi_lt95_percent",
    "odi_lt90_percent",
    "odi_lt85_percent",
    "odi_lt80_percent",
    "odi_lt70_percent",
    "odi_lt60_percent",
    "apnea_counts",

    # Heart rate
    "hr_avg",
    "hr_max",
    "hr_lowest",

    # Respiratory rate
    "resp_avg",
    "resp_max",
    "resp_lowest",

    # Sleep skin temperature
    "skin_temp_avg",
    "skin_temp_max",
    "skin_temp_lowest"
]
