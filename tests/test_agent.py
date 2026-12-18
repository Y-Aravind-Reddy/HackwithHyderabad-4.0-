from __future__ import annotations

import pytest

from backend.app.agent import DealAgent, build_system_prompt
from backend.app.accounts import get_account
from backend.app.memory import MemoryUnavailableError

from tests.fakes import FakeLLM, FakeMemory, hit

MODELS = ["openai/gpt-oss-120b", "qwen/qwen3-32b"]


def make_agent(memory: FakeMemory, llm: FakeLLM) -> DealAgent:
    return DealAgent(memory=memory, llm=llm, models=MODELS, recall_limit=3)


async def test_with_memory_recalls_injects_history_and_retains_exchange():
    memory = FakeMemory(hits=[hit("Marcus objected to per-seat pricing at $560k list.", topic="objection")])
    llm = FakeLLM(answer="Offer the site-based licence first.", topic="objection", memories_used=[1])
    agent = make_agent(memory, llm)

    result = await agent.ask("northwind-freight", "How do I handle Marcus?", use_memory=True)

    assert memory.recall_calls == [("northwind-freight", "How do I handle Marcus?", 3)]
    system = llm.calls[0]["system"]
    assert "Marcus objected to per-seat pricing at $560k list." in system
    assert "[M1]" in system
    assert result.mode == "with_memory"
    assert result.cited == [1]
    assert result.retained is not None
    assert len(memory.retained) == 1
    saved = memory.retained[0]
    assert saved["account_id"] == "northwind-freight"
    assert saved["metadata"]["topic"] == "objection"
    assert saved["metadata"]["account_name"] == "Northwind Freight Co."
    assert saved["content"] == "Rep note about Northwind Freight Co.: How do I handle Marcus?"
    assert "Offer the site-based licence first." not in saved["content"]  # agent answer is not stored


async def test_without_memory_never_recalls_or_retains():
    memory = FakeMemory(hits=[hit("should never be seen")])
    llm = FakeLLM()
    agent = make_agent(memory, llm)

    result = await agent.ask("helix-diagnostics", "What is our position?", use_memory=False)

    assert memory.recall_calls == []
    assert memory.retained == []
    assert "should never be seen" not in llm.calls[0]["system"]
    assert "No account history is available" in llm.calls[0]["system"]
    assert result.mode == "without_memory"
    assert result.retained is None
    assert result.recalled == []


async def test_recall_outage_degrades_to_answer_with_warning():
    memory = FakeMemory(fail=True)
    llm = FakeLLM()
    agent = make_agent(memory, llm)

    result = await agent.ask("brightline-outdoor", "Can we slip go-live?", use_memory=True)

    assert result.answer == llm.answer
    assert any("Memory recall unavailable" in w for w in result.warnings)
    assert any("not saved to memory" in w for w in result.warnings)
    assert result.retained is None


async def test_compare_runs_both_modes_and_only_the_memory_side_retains():
    memory = FakeMemory(hits=[hit("Elena asked for 10% off.", topic="pricing")])
    llm = FakeLLM()
    agent = make_agent(memory, llm)

    compared = await agent.compare("brightline-outdoor", "What discount can I give?")

    assert compared.without_memory.mode == "without_memory"
    assert compared.with_memory.mode == "with_memory"
    assert len(memory.retained) == 1
    assert len(llm.calls) == 2


def test_system_prompt_lists_crm_record_and_numbered_history():
    profile = get_account("northwind-freight")
    prompt = build_system_prompt(profile, [hit("Fact one.", date="2026-04-14")])
    assert "Northwind Freight Co." in prompt
    assert "$420,000" in prompt
    assert "[M1] (2026-04-14, topic=pricing) Fact one." in prompt


async def test_unknown_account_is_rejected_before_any_call():
    memory = FakeMemory()
    llm = FakeLLM()
    agent = make_agent(memory, llm)
    from backend.app.accounts import UnknownAccountError

    with pytest.raises(UnknownAccountError):
        await agent.ask("nope", "hi", use_memory=True)
    assert llm.calls == [] and memory.recall_calls == []
