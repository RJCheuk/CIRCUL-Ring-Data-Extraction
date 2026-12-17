# CIRCUL Modular v11

This is the modularized version of the validated `circul_extraction_priority2_with_activity_insight_workouts_v11.py` script.

## Run

From this folder, with Appium already running and the same Python environment you used for the monolithic script:

```bash
python main.py
```

The runtime behavior, date configuration, Appium capabilities, extraction phases, Workout extraction, and Excel export logic are preserved from v11.

## Structure

```text
CIRCUL_Modular_v11/
├── main.py                       # single command entry point
├── circul/
│   ├── config.py                 # START_DATE, END_DATE, Appium/device/output config
│   ├── driver.py                 # create_driver
│   ├── calendar_utils.py         # calendar/date selection
│   ├── navigation.py             # Home + Daily Flow navigation
│   ├── ui_helpers.py             # shared Android/XML/value parsers
│   ├── schemas.py                # shared field lists
│   ├── bp.py                     # BP Forecast
│   ├── sleep.py                  # Sleep / Nap / Sleep Apnea
│   ├── daily_flow.py             # Daily Flow phase + dedupe/reporting
│   ├── hrv.py                    # HRV
│   ├── activity_navigation.py    # Activity page open/return/scroll
│   ├── activity.py               # daily Activity + Activity phase orchestration
│   ├── workout.py                # Workout summary + Workout Detail
│   ├── insight.py                # Body Energy + Heart Health Predictions
│   ├── conversion.py             # Converted-sheet transformations
│   ├── excel_export.py           # Original / Converted / Workout Detail output
│   └── orchestrator.py           # complete end-to-end workflow
└── reference/
    └── circul_extraction_priority2_with_activity_insight_workouts_v11.py
```

## Where to edit common things

- Change date range: `circul/config.py`
- BP logic: `circul/bp.py`
- Sleep logic: `circul/sleep.py`
- HRV logic: `circul/hrv.py`
- Activity daily summary: `circul/activity.py`
- Activity page navigation/scrolling: `circul/activity_navigation.py`
- Workout: `circul/workout.py`
- Body Energy / HHP: `circul/insight.py`
- Excel layout/formatting: `circul/excel_export.py`
- Unit/numeric conversion: `circul/conversion.py`
- Whole workflow order: `circul/orchestrator.py`

## Important design rule

The first modular pass intentionally does **not** redesign working algorithms. It moves the validated functions into modules and makes dependencies explicit. This keeps debugging localized while minimizing regression risk.
