# CIRCUL Ring Data Extraction

Python + Appium automation for extracting structured health measurements from the CIRCUL Android application and exporting them to analysis-ready Excel workbooks.

## Current status

The repository root contains the **current December 2026 UI-redesign version**. CIRCUL changed its Android navigation from the earlier Daily Flow / Insight-centered layout to a bottom-tab layout with a Metrics feed. The current production workflow therefore uses Metrics as its primary entry point for supported modules.

Current validated production path:

```text
main.py
  -> circul/orchestrator.py
  -> Metrics date selection
  -> Metrics summary scan
  -> Sleep -> Detail Sleep Information
  -> Activity detail
  -> Body Energy inline expansion
  -> standalone HRV detail
  -> Sleep Apnea inline expansion when available
  -> Data Verification
  -> Abnormal Values screening
  -> Excel export
```

The regression baseline used during the UI migration was `2026-10-10`.

## Repository layout

```text
.
├── main.py
├── circul/                     # current production package
├── tests/                      # selected current regression tests
├── tools/                      # diagnostics / result verification
├── docs/                       # current protocol
├── archive/
│   ├── pre-ui-redesign-v11/   # complete modular snapshot before the UI redesign
│   └── monolith-milestones/   # selected v7-v11 development milestones
├── CHANGELOG.md
├── requirements.txt
└── .gitignore
```

The `archive/` directory is intentional: it preserves the development history without mixing obsolete runtime code into the current production package.

## Setup

Tested development stack:

- macOS
- Android Studio Emulator / Pixel 7
- Android API 34
- Java 17
- Appium 3.x
- UiAutomator2
- Python virtual environment

Install Python dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Install Appium and the Android driver separately:

```bash
npm install -g appium
appium driver install uiautomator2
```

## Run

Update the target date range in:

```text
circul/config.py
```

Terminal 1:

```bash
appium
```

Terminal 2:

```bash
source .venv/bin/activate
python main.py
```

## Codex Agent integration

This repository includes a project-local Codex skill under
`.agents/skills/circul-extraction/`. When the repository is opened in Codex,
the skill provides the operational workflow for environment checks, extraction,
workbook validation, and UI-change diagnosis. The production parsers remain in
`circul/`; the Agent layer operates around them.

Run the complete Agent wrapper for a date range:

```bash
python .agents/skills/circul-extraction/scripts/run_extraction.py \
  --start-date 2026-10-10 \
  --end-date 2026-10-10
```

Check readiness without starting extraction:

```bash
python .agents/skills/circul-extraction/scripts/preflight_check.py
```

Validate an existing workbook without opening Appium:

```bash
python .agents/skills/circul-extraction/scripts/validate_output.py \
  --workbook CIRCUL_DATA_2026-10-10_to_2026-10-10.xlsx \
  --start-date 2026-10-10 \
  --end-date 2026-10-10
```

One-off date overrides do not edit `circul/config.py`:

```bash
python main.py --start-date 2026-11-01 --end-date 2026-11-14
```

## Current UI-redesign coverage

Validated in the current Metrics-based workflow:

- Sleep detail
- Activity detail
- BP Forecasts from the Metrics card
- Workout summary and per-workout detail from Metrics Activity
- Nap detail entered from the expanded Metrics Sleep summary
- Body Energy inline detail
- HRV detail
- Sleep Apnea card/detail when data exist
- Data Verification for currently independent comparable summary/detail fields
- Abnormal-value screening for values available to the current production path
- Excel Original / Converted outputs

Some capabilities that existed in the pre-redesign workflow are retained in source/archive but are not currently part of the Metrics-only production path, including BP calibration, Heart Health, legacy Daily Flow summary, and legacy My Metrics. See the protocol and `CHANGELOG.md` for details.

### Current UI-limited Sleep fields

The current Metrics UI was inspected on the regression date `2026-10-10`.
The following fields remain blank by design because the UI does not expose
their values in either the Metrics Sleep summary or `Detail Sleep Information`:

- `Still Needed Time`
- `Awake Percent`

The extractor does not hard-code `0min` or derive `Awake Percent` from an
assumed denominator. REM, Light, and Deep percentages are retained because
the UI explicitly displays those percentages.

## Historical versions

`archive/pre-ui-redesign-v11/` contains the modular workflow before the December 2026 CIRCUL UI redesign. It preserves the older Daily Flow / Insight architecture as a complete code snapshot.

`archive/monolith-milestones/` preserves selected development milestones rather than every intermediate scratch file:

- v7 — Original / Converted export milestone
- v8 — Activity integration milestone
- v9 — Activity + BP fix milestone
- v10 — Insight integration milestone
- v11 — Activity + Insight + Workout monolithic milestone before modularization

This keeps the repository readable while preserving evidence of the project's technical evolution.

## Tests

Selected regression scripts are under `tests/`.

For example:

```bash
PYTHONPATH=. python tests/test_metrics_v3_strict.py
PYTHONPATH=. python tests/test_abnormal_values.py
```

The production-adapter test expects a locally generated regression JSON and that JSON is intentionally ignored by Git:

```bash
PYTHONPATH=. python tests/test_metrics_production_adapter.py metrics_v3_strict_test_2026-10-10.json
```

## Research-data hygiene

Generated Excel workbooks, screenshots, Android XML dumps, UI inspection bundles, emulator debug output, local virtual environments, IDE metadata, and test-result JSON files are intentionally excluded from version control.

Do **not** commit participant-level research data or credentials to this repository. Keep research data only in approved storage locations.

## Documentation

The **full operating protocol and step-by-step extraction guide** is maintained in Google Docs:

[CIRCUL Ring Data Extraction Protocol — Google Doc](https://docs.google.com/document/d/1BPdydw7ip5SgsYL5SJm0ZVazXTyEzQhQiTINa8f3OFQ/edit?usp=sharing)

This GitHub README is intentionally a concise project overview, repository map, setup guide, and coverage summary. The Google Doc is the detailed operational reference for running the workflow, interpreting the UI, and following the extraction protocol.

The repository also includes a versioned local copy of the current protocol:

```text
docs/CIRCUL_Ring_Data_Extraction_Protocol_v0.3_UI_Redesign.docx
```
