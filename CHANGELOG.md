# Development History

This file records the major development milestones intentionally preserved in this repository. It is not a list of every temporary probe or debug attempt.

## December 2026 — Codex Agent integration

- Added a project-local `circul-extraction` skill and root `AGENTS.md`.
- Added preflight, extraction-wrapper, workbook-validation, date-range, setup,
  and debug-bundle tools for Codex-assisted operation.
- Added one-off CLI date overrides without editing persisted configuration.
- Kept the deterministic Metrics extraction engine separate from the Agent
  operator layer.

## December 2026 — Metrics UI field-availability audit

Inspected the live Android hierarchy for the regression date `2026-10-10`.
The current Metrics UI does not expose `Still Needed Time` in either the Sleep
summary or `Detail Sleep Information`, and the Awake row exposes `44min`
without a percentage. These values therefore remain blank rather than being
hard-coded or calculated with an unverified denominator. REM, Light, and Deep
percentages remain parser-backed because the UI explicitly displays them.

## December 2026 — CIRCUL UI redesign migration

The CIRCUL Android UI changed substantially. The production workflow was migrated from the earlier Daily Flow / Insight-oriented navigation to the new Metrics-centered layout.

Key changes:

- Added `circul/metrics_navigation.py`.
- Added `circul/metrics_v2.py` as the new Metrics extraction layer.
- Added `circul/metrics_adapter.py` to map Metrics results into the existing export/verification interfaces.
- Updated `circul/orchestrator.py` to use the Metrics-only production workflow.
- Validated module-level navigation rather than accepting hierarchy changes as successful navigation.
- Sleep now opens the full `Detail Sleep Information` page from the Sleep module.
- HRV now opens the standalone HRV module/detail rather than using a Sleep submetric as a substitute.
- Body Energy uses the validated inline expanded-card parser.
- Sleep Apnea correctly distinguishes a structurally present card from a date with actual data.
- Retained the existing Excel exporter, Data Verification engine, and Abnormal Values engine for compatibility.

Regression date used heavily during migration: `2026-10-10`.

## Pre-UI-redesign modular v11

Preserved under:

```text
archive/pre-ui-redesign-v11/
```

This snapshot represents the complete modular architecture before the December UI redesign. It includes the earlier Daily Flow, Insight, Insight All, Nap, BP, HRV, Activity, Body Energy, Heart Health, verification, abnormal-value, conversion, and Excel-export modules.

## Historical monolithic milestones

Preserved under:

```text
archive/monolith-milestones/
```

The selected files show the evolution from a large single-script extractor into the modular v11 architecture:

1. `v7_original_converted.py`
2. `v8_activity.py`
3. `v9_activity_bpfix.py`
4. `v10_activity_insight.py`
5. `v11_activity_insight_workouts.py`

Intermediate screenshots, XML dumps, generated workbooks, experimental bundles, duplicate zip files, virtual environments, Python caches, and IDE files were intentionally excluded from the GitHub-ready repository.
