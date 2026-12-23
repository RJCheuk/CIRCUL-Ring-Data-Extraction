# CIRCUL project instructions

This repository is a Python/Appium research-data extraction project.

## Agent workflow

- Use the `circul-extraction` project skill for setup, preflight, extraction,
  workbook validation, and UI-change diagnosis.
- Run from the repository root.
- Prefer `scripts/run_extraction.py` for a production run. It performs
  preflight and validates the generated workbook.
- Use CLI date overrides for one-off runs; do not edit `circul/config.py` for
  a temporary date range.
- When diagnosing a UI change, capture XML/screenshots first and make the
  smallest isolated parser change.

## Data safety

- Never commit workbooks, screenshots, XML dumps, logs, debug bundles,
  credentials, or participant identifiers.
- Preserve raw extracted values; conversions and screening are downstream.
- A structurally present module with no measurement for a date can be a valid
  no-data state.

## Verification

After Python changes, run the focused tests and `git diff --check`.
