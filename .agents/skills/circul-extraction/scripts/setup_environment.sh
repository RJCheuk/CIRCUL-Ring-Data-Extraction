#!/usr/bin/env bash
set -u

MODE="${1:---check}"
if [[ "$MODE" != "--check" && "$MODE" != "--install" ]]; then
  echo "Usage: $0 [--check|--install]" >&2
  exit 2
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"

pass=0
fail=0
check_command() {
  if command -v "$1" >/dev/null 2>&1; then
    printf 'PASS  %-20s %s\n' "$1" "$(command -v "$1")"
    pass=$((pass + 1))
  else
    printf 'FAIL  %-20s not found\n' "$1"
    fail=$((fail + 1))
  fi
}

echo "CIRCUL Extraction Agent — environment $MODE"
for command in python3 node npm adb appium java; do
  check_command "$command"
done

if [[ ! -x "$ROOT/.venv/bin/python" && "$MODE" == "--install" ]]; then
  python3 -m venv "$ROOT/.venv"
fi

PY="$ROOT/.venv/bin/python"
if [[ -x "$PY" ]]; then
  if [[ "$MODE" == "--install" ]]; then
    "$PY" -m pip install -r requirements.txt
  fi
  if "$PY" -c 'import appium, selenium, pandas, openpyxl' >/dev/null 2>&1; then
    printf 'PASS  %-20s installed\n' "python-dependencies"
    pass=$((pass + 1))
  else
    printf 'FAIL  %-20s run with --install\n' "python-dependencies"
    fail=$((fail + 1))
  fi
else
  printf 'FAIL  %-20s .venv missing\n' "python-venv"
  fail=$((fail + 1))
fi

echo "Summary: $pass PASS, $fail FAIL"
(( fail == 0 ))
