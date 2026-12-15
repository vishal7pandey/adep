"""Per-run token-usage accounting for the new engine (ADE-42).

The pydantic-ai agent's own ``result.usage()`` reads zero on reasoning-class
models: ``RequestUsage.extract`` delegates to genai-prices, which emits
``output_reasoning_tokens`` — a field ``RequestUsage`` does not accept — and the
resulting ``TypeError`` is swallowed, leaving every request's tokens at 0 while
``requests`` still increments. Rather than depend on that broken path, this
module meters the OpenAI SDK's ``Completions.create`` / ``AsyncCompletions.create``
at class level for the duration of a run — the same technique as
``src/eval/usage_meter.py`` — and records every call's ``response.usage``
verbatim, which is exactly what the API returned.

Because the meter sits below both the agent (pydantic-ai's own client) and the
perception tools (``vlm_azure``'s shared client), one ledger captures agent
requests *and* tool VLM calls — the sum AC1 requires.

Calls are classified ``vlm`` when the request messages contain an image part
(the perception tools always send ``image_url`` content) and ``llm`` otherwise;
each kind is priced with its own configured per-1K rates.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Iterator

from openai.resources.chat.completions import AsyncCompletions, Completions

from src.config import settings

logger = logging.getLogger(__name__)


def _count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _is_vlm_request(kwargs: dict[str, Any]) -> bool:
    """True when the request carries an image (perception-tool call)."""
    for message in kwargs.get("messages") or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
    return False


@dataclass
class CallUsage:
    """One chat-completion call's usage as reported by the API."""

    kind: str  # "llm" | "vlm"
    model: str
    prompt_tokens: int
    completion_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class UsageLedger:
    """Accumulated per-call usage for a single run."""

    calls: list[CallUsage] = field(default_factory=list)

    @property
    def llm_calls(self) -> int:
        return sum(1 for c in self.calls if c.kind == "llm")

    @property
    def vlm_calls(self) -> int:
        return sum(1 for c in self.calls if c.kind == "vlm")

    @property
    def prompt_tokens(self) -> int:
        return sum(c.prompt_tokens for c in self.calls)

    @property
    def completion_tokens(self) -> int:
        return sum(c.completion_tokens for c in self.calls)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def cost_usd(self) -> float:
        """Cost from the configured per-1K prices, split by call kind."""
        cost = 0.0
        for call in self.calls:
            if call.kind == "vlm":
                pin, pout = (
                    settings.vlm_pricing_input_per_1k,
                    settings.vlm_pricing_output_per_1k,
                )
            else:
                pin, pout = (
                    settings.llm_pricing_input_per_1k,
                    settings.llm_pricing_output_per_1k,
                )
            cost += call.prompt_tokens * pin / 1000 + call.completion_tokens * pout / 1000
        return cost

    def summary(self) -> dict[str, Any]:
        return {
            "calls": len(self.calls),
            "llm_calls": self.llm_calls,
            "vlm_calls": self.vlm_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": round(self.cost_usd(), 6),
        }


_active_ledger: ContextVar[UsageLedger | None] = ContextVar("ade_usage_ledger", default=None)


def current_ledger() -> UsageLedger | None:
    """The ledger for the run in progress, or None outside a metered run."""
    return _active_ledger.get()


def _record(ledger: UsageLedger, response: Any, kwargs: dict[str, Any]) -> None:
    usage = getattr(response, "usage", None)
    model = ""
    try:
        model = response.model or ""
    except AttributeError:
        pass
    if not model:
        model = str(kwargs.get("model") or "")
    ledger.calls.append(
        CallUsage(
            kind="vlm" if _is_vlm_request(kwargs) else "llm",
            model=model,
            prompt_tokens=_count(getattr(usage, "prompt_tokens", 0)),
            completion_tokens=_count(getattr(usage, "completion_tokens", 0)),
        )
    )


@contextmanager
def usage_context() -> Iterator[UsageLedger]:
    """Meter every chat-completion call made inside the block into a ledger.

    Wraps ``Completions.create`` / ``AsyncCompletions.create`` class-wide for the
    duration, so the pydantic-ai agent's requests and the perception tools' VLM
    calls are both captured. Reentrant use is refused, matching UsageMeter.
    """
    ledger = UsageLedger()
    token = _active_ledger.set(ledger)
    sync_create, async_create = Completions.create, AsyncCompletions.create
    try:

        def metered_sync(*args: Any, **kwargs: Any) -> Any:
            response = sync_create(*args, **kwargs)
            _record(ledger, response, kwargs)
            return response

        async def metered_async(*args: Any, **kwargs: Any) -> Any:
            response = await async_create(*args, **kwargs)
            _record(ledger, response, kwargs)
            return response

        Completions.create = metered_sync  # type: ignore[method-assign]
        AsyncCompletions.create = metered_async  # type: ignore[method-assign]
        try:
            yield ledger
        finally:
            Completions.create = sync_create  # type: ignore[method-assign]
            AsyncCompletions.create = async_create  # type: ignore[method-assign]
    finally:
        _active_ledger.reset(token)


def sync_ledger_into_budget(budget: Any) -> None:
    """Feed the active ledger's totals into a BudgetTracker exactly once.

    Called by the ``budget_status`` tool so the agent sees real token spend, not
    only per-tool estimates. Idempotent: only calls added since the last sync are
    recorded, tracked on the ledger itself.
    """
    ledger = current_ledger()
    if ledger is None:
        return
    synced = getattr(budget, "_usage_synced", 0)
    for call in ledger.calls[synced:]:
        budget.record_usage(call.prompt_tokens, call.completion_tokens, call.kind)
    budget._usage_synced = len(ledger.calls)  # noqa: SLF001 - same package family
