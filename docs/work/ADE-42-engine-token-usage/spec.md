# ADE-42 — New engine reports zero token usage on real runs

## Problem

On a real run (gpt-5.4-mini, DEXPI C02V03) `result.usage()` reported
`requests=8` but `total_tokens=0`, even though the perception tools' VLM calls
consumed ~12k tokens. `BudgetTracker` cost accounting therefore read ~zero,
which blocks ADE-31's cost-per-run.

## Root cause

Two independent gaps:

1. **pydantic-ai usage extraction is broken for reasoning-class models.**
   `RequestUsage.extract` delegates to genai-prices, which emits
   `output_reasoning_tokens` (from `completion_tokens_details.reasoning_tokens`,
   always present on gpt-5.x responses). `RequestUsage` has no such field, so
   construction raises `TypeError`, which pydantic-ai swallows — every request's
   tokens stay 0 while `requests` still increments.
2. **Tool VLM calls bypass the agent entirely.** `vlm_azure.vlm` makes direct
   SDK calls; even a working `result.usage()` would only count agent requests,
   never perception-tool spend.

## Requirements

- R1: Reported per-run tokens = agent requests + tool VLM calls, taken from the
  API's own `response.usage` fields.
- R2: `BudgetTracker` receives real agent and tool tokens and computes cost
  with the configured per-1K prices; verifiable hermetically with a fake client.
- R3: ADE-31 cost-per-run uses this engine-reported number, not a side channel.

## Acceptance criteria

- AC1: A run's usage report equals the sum of `response.usage` over every
  chat-completion call made during the run (agent + tools).
- AC2: `BudgetTracker.spend` accumulates real input/output tokens and cost
  priced by `llm_pricing_*` / `vlm_pricing_*` settings; `budget_status`
  surfaces token counts.
- AC3: `pid_compare` records per-run calls/tokens from the engine's own
  `usage_report()` when available.

## Blast radius

`src/engine/` (new `usage.py`, `budget.py`, `agent.py`), `src/eval/pid_engines.py`,
`src/eval/pid_compare.py`. No API or schema changes; `UsageMeter` (eval-side cap)
untouched.
