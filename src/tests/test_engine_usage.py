"""Engine-side token accounting (ADE-42): usage_context meters every chat call
and BudgetTracker prices it — all hermetic, no network."""

import asyncio
from types import SimpleNamespace

import pytest
from openai import AsyncOpenAI, OpenAI
from openai.resources.chat.completions import AsyncCompletions, Completions

from src.engine.budget import BudgetTracker
from src.engine.usage import current_ledger, sync_ledger_into_budget, usage_context


def _sync() -> Completions:
    return OpenAI(api_key="test-key", base_url="http://127.0.0.1:9").chat.completions


def _async() -> AsyncCompletions:
    return AsyncOpenAI(api_key="test-key", base_url="http://127.0.0.1:9").chat.completions


def _response(prompt: int, completion: int, model: str = "gpt-5.4-mini") -> SimpleNamespace:
    return SimpleNamespace(
        model=model,
        usage=SimpleNamespace(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
        ),
    )


@pytest.fixture
def fake_create(monkeypatch):
    calls = {"sync": 0, "async": 0}

    def sync_create(self, **kwargs):
        calls["sync"] += 1
        prompt, completion = (100, 40) if "image_url" in str(kwargs.get("messages")) else (200, 60)
        return _response(prompt, completion)

    async def async_create(self, **kwargs):
        calls["async"] += 1
        return _response(50, 10)

    monkeypatch.setattr(Completions, "create", sync_create)
    monkeypatch.setattr(AsyncCompletions, "create", async_create)
    return calls


TEXT_MESSAGES = [{"role": "user", "content": "extract this"}]
IMAGE_MESSAGES = [
    {
        "role": "user",
        "content": [
            {"type": "text", "text": "what is here?"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,x"}},
        ],
    }
]


class TestLedger:
    def test_captures_agent_and_tool_calls_with_api_usage(self, fake_create):
        """AC1: one ledger sums agent requests and VLM tool calls."""
        client = _sync()
        with usage_context() as ledger:
            client.create(model="gpt-5.4-mini", messages=TEXT_MESSAGES)
            client.create(model="gpt-5.4-mini", messages=IMAGE_MESSAGES)
            asyncio.run(_async().create(model="gpt-5.4-mini", messages=TEXT_MESSAGES))

        assert fake_create == {"sync": 2, "async": 1}
        assert len(ledger.calls) == 3
        assert ledger.llm_calls == 2
        assert ledger.vlm_calls == 1
        # agent llm: 200+60, vlm: 100+40, async llm: 50+10
        assert ledger.prompt_tokens == 350
        assert ledger.completion_tokens == 110
        assert ledger.total_tokens == 460

    def test_cost_uses_configured_per_1k_prices_by_kind(self):
        """AC2: exact cost from settings prices, llm and vlm priced separately."""
        from src.config import settings

        client = _sync()
        monkey_create = Completions.create

        def fixed(self, **kwargs):
            return _response(1000, 500)

        Completions.create = fixed
        try:
            with usage_context() as ledger:
                client.create(model="m", messages=TEXT_MESSAGES)
                client.create(model="m", messages=IMAGE_MESSAGES)
        finally:
            Completions.create = monkey_create

        expected = (
            1000 * settings.llm_pricing_input_per_1k / 1000
            + 500 * settings.llm_pricing_output_per_1k / 1000
            + 1000 * settings.vlm_pricing_input_per_1k / 1000
            + 500 * settings.vlm_pricing_output_per_1k / 1000
        )
        assert ledger.cost_usd() == pytest.approx(expected)

    def test_summary_shape_for_pid_compare(self, fake_create):
        with usage_context() as ledger:
            _sync().create(model="m", messages=TEXT_MESSAGES)
        report = ledger.summary()
        assert report["calls"] == 1
        assert report["prompt_tokens"] == 200
        assert report["completion_tokens"] == 60
        assert report["cost_usd"] > 0

    def test_no_ledger_outside_context(self):
        assert current_ledger() is None


class TestBudgetSync:
    def test_sync_feeds_tracker_once_with_exact_cost(self, fake_create):
        """AC2: BudgetTracker receives agent+tool tokens, priced per configured rates."""
        from src.config import settings

        tracker = BudgetTracker()
        client = _sync()
        with usage_context():
            client.create(model="m", messages=TEXT_MESSAGES)  # 200/60 llm
            client.create(model="m", messages=IMAGE_MESSAGES)  # 100/40 vlm
            sync_ledger_into_budget(tracker)
            sync_ledger_into_budget(tracker)  # idempotent: no double count

        expected_cost = (
            200 * settings.llm_pricing_input_per_1k / 1000
            + 60 * settings.llm_pricing_output_per_1k / 1000
            + 100 * settings.vlm_pricing_input_per_1k / 1000
            + 40 * settings.vlm_pricing_output_per_1k / 1000
        )
        assert tracker.spend.input_tokens == 300
        assert tracker.spend.output_tokens == 100
        assert tracker.spend.llm_calls == 1
        assert tracker.spend.vlm_calls == 1
        assert tracker.spend.cost_usd == pytest.approx(expected_cost)
        status = tracker.status()
        assert status["tokens"]["input"] == 300
        assert status["tokens"]["vlm_calls"] == 1

    def test_sync_is_noop_without_ledger(self):
        tracker = BudgetTracker()
        sync_ledger_into_budget(tracker)
        assert tracker.spend.input_tokens == 0
