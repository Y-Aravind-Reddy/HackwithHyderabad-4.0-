"""Test doubles for the memory store and the LLM. No network calls."""

from __future__ import annotations

from datetime import datetime

from backend.app.llm import Brief, LLMError
from backend.app.memory import MemoryHit, MemoryUnavailableError


class FakeMemory:
    def __init__(self, hits: list[MemoryHit] | None = None, fail: bool = False) -> None:
        self.hits = hits or []
        self.fail = fail
        self.retained: list[dict] = []
        self.recall_calls: list[tuple[str, str, int]] = []
        self.reset_calls: list[str] = []

    async def retain(self, account_id, content, metadata, timestamp=None):
        if self.fail:
            raise MemoryUnavailableError("retain failed: simulated outage")
        self.retained.append(
            {"account_id": account_id, "content": content, "metadata": metadata, "timestamp": timestamp}
        )

    async def recall(self, account_id, query, limit):
        self.recall_calls.append((account_id, query, limit))
        if self.fail:
            raise MemoryUnavailableError("recall failed: simulated outage")
        return self.hits[:limit]

    async def list_memories(self, account_id, limit):
        return [
            MemoryHit(id=r["content"][:8], text=r["content"], metadata=r["metadata"])
            for r in self.retained[:limit]
        ]

    async def reset(self, account_id):
        self.reset_calls.append(account_id)
        self.retained.clear()


class FakeLLM:
    def __init__(self, answer: str = "Lead with the ROI model.", topic: str = "pricing",
                 memories_used: list[int] | None = None, fail: bool = False) -> None:
        self.answer = answer
        self.topic = topic
        self.memories_used = memories_used or []
        self.fail = fail
        self.calls: list[dict] = []

    async def complete_brief(self, system, user, models):
        self.calls.append({"system": system, "user": user, "models": models})
        if self.fail:
            raise LLMError("No model returned a usable answer. simulated")
        return Brief(
            topic=self.topic,
            answer=self.answer,
            memories_used=self.memories_used,
            model=models[0],
            parse_mode="tool_call",
        )


def hit(text: str, topic: str = "pricing", date: str = "2026-05-27", hit_id: str = "m1") -> MemoryHit:
    return MemoryHit(
        id=hit_id,
        text=text,
        type="world",
        occurred_at=f"{date}T00:00:00+00:00",
        metadata={"topic": topic, "date": date, "account_id": "northwind-freight"},
    )


UTC_NOW = datetime(2026, 12, 18)
