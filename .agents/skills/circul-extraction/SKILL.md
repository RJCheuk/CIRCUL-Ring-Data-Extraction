---
name: circul-extraction
description: Run, validate, and troubleshoot the CIRCUL Ring Metrics extraction workflow using the deterministic Python/Appium engine.
---

# CIRCUL extraction Agent skill

Use this skill as the operator layer around `circul/`. The production parser
remains the source of truth for measurements; the Agent performs environment
checks, selects the operational command, validates the workbook, and explains
failures.

## Choose the operation

- Setup or dependency question: run `scripts/setup_environment.sh --check`.
- Readiness question: run `scripts/preflight_check.py`.
- Extraction request: run `scripts/run_extraction.py --start-date ... --end-date ...`.
- Existing workbook: run `scripts/validate_output.py --workbook ...`.
- UI-change diagnosis: collect a local debug bundle, inspect XML/logs, then
  propose the smallest parser patch.

## Current production scope

The current Metrics workflow covers Sleep, Activity, BP Forecast, Workout,
Nap, Body Energy, HRV, Sleep Apnea when data exist, verification, abnormal
value screening, and Excel export. HRV Summary and HRV Detail are kept as
separate sources.

`Sleep: Still Needed` remains blank when the current UI does not expose a
value. Never hard-code a missing value as `0min`.

## Safety

Do not request or store credentials. Do not commit generated research data,
logs, XML, screenshots, or debug bundles. Treat a valid no-data card as a
warning rather than an extraction failure.
