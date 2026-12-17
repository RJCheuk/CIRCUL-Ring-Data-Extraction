# Tests

Only selected current regression tests are kept here. Development-only V2 experiments, UI dumps, generated JSON results, and one-off probes were excluded from the GitHub-ready repository.

Run from the repository root with the package on `PYTHONPATH`:

```bash
PYTHONPATH=. python tests/test_metrics_v3_strict.py
PYTHONPATH=. python tests/test_abnormal_values.py
```

The adapter test requires a locally generated V3 strict result JSON:

```bash
PYTHONPATH=. python tests/test_metrics_production_adapter.py metrics_v3_strict_test_2026-10-10.json
```
