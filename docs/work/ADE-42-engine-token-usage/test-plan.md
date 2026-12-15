# ADE-42 — test plan

| AC | Test | File |
|----|------|------|
| AC1 | `test_captures_agent_and_tool_calls_with_api_usage` — sync+async calls, llm/vlm classification, token sums | `src/tests/test_engine_usage.py` |
| AC2 | `test_cost_uses_configured_per_1k_prices_by_kind`, `test_sync_feeds_tracker_once_with_exact_cost` | `src/tests/test_engine_usage.py` |
| AC2 | `test_sync_is_noop_without_ledger` | `src/tests/test_engine_usage.py` |
| AC3 | `test_engine_usage_report_overrides_meter_deltas` | `src/tests/test_pid_compare.py` |

## Audit

Ran `python -m pytest src/tests/test_engine_usage.py src/tests/test_pid_compare.py
src/tests/test_engine_budget.py` on the branch: 45 passed. Ruff clean on all
touched files. Two unrelated local failures (`test_budget.py::test_get_budget`,
`test_pid_engines.py` OCR-provider hygiene) are the known PyMuPDF native-DLL
Device Guard limitation on this machine; they pass in CI.
