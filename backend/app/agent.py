"""Deal-intelligence agent: recall -> answer -> retain.

With memory:    recall relevant account history, answer with it, retain the rep's question.
Without memory: answer from the CRM profile only. No recall, no retain.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from .accounts import AccountProfile, get_account
from .llm import Brief, GroqClient
from .memory import MemoryHit, MemoryStore, MemoryUnavailableError

Mode = Literal["with_memory", "without_memory"]


class RecalledMemory(BaseModel):
    number: int
    id: str
    text: str
    type: str | None = None
    occurred_at: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class RetainedMemory(BaseModel):
    content: str
    metadata: dict[str, str]


class AgentAnswer(BaseModel):
    mode: Mode
    account_id: str
    question: str
    answer: str
    topic: str
    model: str
    parse_mode: str
    cited: list[int] = Field(default_factory=list)
    recalled: list[RecalledMemory] = Field(default_factory=list)
    retained: RetainedMemory | None = None
    warnings: list[str] = Field(default_factory=list)
    latency_ms: int


class CompareAnswer(BaseModel):
    account_id: str
    question: str
    without_memory: AgentAnswer
    with_memory: AgentAnswer


SYSTEM_PROMPT = """You are a deal-intelligence assistant briefing an enterprise sales rep before a customer interaction.
Be specific and concise. Use the CRM record for facts about the account.
{history_block}
Rules:
- Never invent figures, names, dates or commitments. If something is unknown, say so.
- When account history is provided, use it where it is relevant and cite items as [M1], [M2].
- Give the rep concrete next actions when the question calls for them."""


def build_system_prompt(profile: AccountProfile, memories: list[MemoryHit] | None) -> str:
    record = "\n".join(
        [
            f"CRM record for {profile.name}:",
            f"- Industry: {profile.industry}",
            f"- Stage: {profile.stage}; deal value ${profile.deal_value_usd:,} for a {profile.term}",
            f"- Rep: {profile.rep}; target close {profile.close_date}",
            f"- Competitor: {profile.competitor}",
            "- Stakeholders: " + "; ".join(profile.stakeholders),
        ]
    )
    if memories is None:
        history_block = "\nNo account history is available to you in this session."
    elif not memories:
        history_block = "\nAccount history: nothing relevant was found in memory for this question."
    else:
        lines = [
            f"[M{i}] ({_date_label(m)}, topic={m.metadata.get('topic', 'n/a')}) {m.text}"
            for i, m in enumerate(memories, start=1)
        ]
        history_block = "\nAccount history recalled from memory:\n" + "\n".join(lines)
    return SYSTEM_PROMPT.format(history_block=f"\n{record}\n{history_block}\n")


def _date_label(hit: MemoryHit) -> str:
    raw = hit.metadata.get("date") or hit.occurred_at or "undated"
    return raw[:10]


class DealAgent:
    def __init__(
        self,
        memory: MemoryStore,
        llm: GroqClient,
        models: list[str],
        recall_limit: int,
    ) -> None:
        if not models:
            raise ValueError("at least one model is required")
        self._memory = memory
        self._llm = llm
        self._models = models
        self._recall_limit = recall_limit

    async def ask(self, account_id: str, question: str, use_memory: bool) -> AgentAnswer:
        started = time.monotonic()
        profile = get_account(account_id)
        warnings: list[str] = []
        recalled: list[MemoryHit] | None = None

        if use_memory:
            try:
                recalled = await self._memory.recall(account_id, question, self._recall_limit)
            except MemoryUnavailableError as exc:
                warnings.append(f"Memory recall unavailable, answered without history: {exc}")

        brief: Brief = await self._llm.complete_brief(
            system=build_system_prompt(profile, recalled if use_memory else None),
            user=question,
            models=self._models,
        )

        retained: RetainedMemory | None = None
        if use_memory:
            retained = await self._retain_exchange(profile, question, brief, warnings)

        return AgentAnswer(
            mode="with_memory" if use_memory else "without_memory",
            account_id=account_id,
            question=question,
            answer=brief.answer,
            topic=brief.topic,
            model=brief.model,
            parse_mode=brief.parse_mode,
            cited=[i for i in brief.memories_used if recalled and 1 <= i <= len(recalled)],
            recalled=[
                RecalledMemory(
                    number=i,
                    id=m.id,
                    text=m.text,
                    type=m.type,
                    occurred_at=m.occurred_at,
                    metadata=m.metadata,
                )
                for i, m in enumerate(recalled or [], start=1)
            ],
            retained=retained,
            warnings=warnings,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    async def compare(self, account_id: str, question: str) -> CompareAnswer:
        without, with_memory = await asyncio.gather(
            self.ask(account_id, question, use_memory=False),
            self.ask(account_id, question, use_memory=True),
        )
        return CompareAnswer(
            account_id=account_id,
            question=question,
            without_memory=without,
            with_memory=with_memory,
        )

    async def _retain_exchange(
        self,
        profile: AccountProfile,
        question: str,
        brief: Brief,
        warnings: list[str],
    ) -> RetainedMemory | None:
        now = datetime.now(timezone.utc)
        # Only the rep's own words are stored. The agent's answer is not: it restates facts
        # already in memory, and storing it made the bank fill with near-duplicates.
        content = f"Rep note about {profile.name}: {question}"
        metadata = {
            "account_id": profile.id,
            "account_name": profile.name,
            "topic": brief.topic,
            "date": now.date().isoformat(),
            "source": "chat",
        }
        try:
            await self._memory.retain(profile.id, content, metadata, timestamp=now)
        except MemoryUnavailableError as exc:
            warnings.append(f"Answer was not saved to memory: {exc}")
            return None
        return RetainedMemory(content=content, metadata=metadata)
