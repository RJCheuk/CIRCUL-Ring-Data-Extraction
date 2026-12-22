# CIRCUL Agent architecture

```text
Codex project instructions
  -> circul-extraction skill
  -> deterministic operator scripts
  -> main.py
  -> circul/orchestrator.py
  -> Metrics extraction, adapter, verification, Excel export
```

The Agent layer does not replace selectors or parsers. It checks readiness,
starts/stops tools when appropriate, validates output, and collects diagnostics.

Current routes include Metrics Sleep, Activity, BP Forecast, Workout, Nap,
Body Energy, HRV, and Sleep Apnea when data exist.
