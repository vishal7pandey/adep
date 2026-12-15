# ADE-42 — plan

Approach: meter below the agent rather than through pydantic-ai's broken
`RequestUsage.extract` path.

## Tasks

1. `src/engine/usage.py` — `usage_context()` context manager wrapping
   `Completions.create` / `AsyncCompletions.create` class-wide for the run
   (same technique as `src/eval/usage_meter.py`), recording each
   `response.usage` verbatim into a `UsageLedger`. Calls classified `vlm` when
   request messages contain an `image_url` part, else `llm`; cost computed from
   `settings.llm_pricing_*` / `vlm_pricing_*`. `sync_ledger_into_budget()` feeds
   new calls into a `BudgetTracker` idempotently.
2. `src/engine/budget.py` — `Spend` gains `input_tokens`, `output_tokens`,
   `llm_calls`, `vlm_calls`; `BudgetTracker.record_usage(input, output, kind)`
   prices tokens via settings; `status()` exposes a `tokens` block.
3. `src/engine/agent.py` — `budget_status` tool calls
   `sync_ledger_into_budget(ctx.deps.budget)` before returning status.
4. `src/eval/pid_engines.py` — `NewEngineAdapter.run` executes inside
   `usage_context()`, stores `ledger.summary()` on `self.last_usage`, exposes
   `usage_report()`.
5. `src/eval/pid_compare.py` — `_one_run` prefers `engine.usage_report()` for
   per-run calls/prompt/completion tokens, falling back to meter deltas.
6. Tests — `src/tests/test_engine_usage.py` (hermetic fake-client tests) and a
   `test_pid_compare.py` case for the `usage_report` preference.

## Risks

- Class-level wrapping of `Completions.create` is global for the duration of
  the context; nested `usage_context` is not supported (same constraint as
  `UsageMeter`). Runs are sequential in the eval harness, so this holds.
- Kind classification is heuristic (image part present => vlm). Both kinds use
  the same chat model today; if a text-only VLM call appears it prices as llm —
  acceptable, prices are configurable.
