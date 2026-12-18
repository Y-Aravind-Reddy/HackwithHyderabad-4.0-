"""The memory layer. Everything Hindsight-specific lives in this file.

The rest of the app depends only on the `MemoryStore` protocol, so the agent can be
tested with a fake store and Hindsight can be swapped out in one place.

Hindsight calls used (from the official `hindsight-client` SDK, async variants):
  - retain:  client.aretain(bank_id, content, metadata, timestamp, tags)
  - recall:  client.arecall(bank_id, query, max_tokens, budget)
  - list:    client.alist_memories(bank_id, limit)
  - reset:   client.adelete_bank(bank_id)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from hindsight_client import Hindsight

RECALL_MAX_TOKENS = 1500
RECALL_BUDGET = "mid"


class MemoryUnavailableError(RuntimeError):
    """Raised when the memory backend cannot be reached or rejects a request."""


@dataclass(frozen=True)
class MemoryHit:
    id: str
    text: str
    type: str | None = None
    occurred_at: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


class MemoryStore(Protocol):
    async def retain(
        self,
        account_id: str,
        content: str,
        metadata: dict[str, str],
        timestamp: datetime | None = None,
    ) -> None: ...

    async def recall(self, account_id: str, query: str, limit: int) -> list[MemoryHit]: ...

    async def list_memories(self, account_id: str, limit: int) -> list[MemoryHit]: ...

    async def reset(self, account_id: str) -> None: ...


def bank_id_for(account_id: str) -> str:
    """One Hindsight memory bank per account. Only URL-safe characters are kept."""
    safe = re.sub(r"[^a-zA-Z0-9_-]", "-", account_id)
    return f"deal-{safe}"[:128]


def _status_of(exc: Exception) -> int | None:
    status = getattr(exc, "status", None)
    return status if isinstance(status, int) else None


class HindsightMemory:
    """MemoryStore backed by a Hindsight server (self-hosted or Hindsight Cloud)."""

    def __init__(self, base_url: str, api_key: str | None, timeout: float) -> None:
        self._client = Hindsight(base_url=base_url, api_key=api_key, timeout=timeout)

    async def retain(
        self,
        account_id: str,
        content: str,
        metadata: dict[str, str],
        timestamp: datetime | None = None,
    ) -> None:
        try:
            await self._client.aretain(
                bank_id=bank_id_for(account_id),
                content=content,
                metadata=metadata,
                timestamp=timestamp,
                tags=[account_id],
            )
        except Exception as exc:  # SDK raises several transport and API error types
            raise MemoryUnavailableError(f"retain failed: {type(exc).__name__}: {exc}") from exc

    async def recall(self, account_id: str, query: str, limit: int) -> list[MemoryHit]:
        try:
            response = await self._client.arecall(
                bank_id=bank_id_for(account_id),
                query=query,
                max_tokens=RECALL_MAX_TOKENS,
                budget=RECALL_BUDGET,
            )
        except Exception as exc:
            raise MemoryUnavailableError(f"recall failed: {type(exc).__name__}: {exc}") from exc
        hits = [
            MemoryHit(
                id=result.id,
                text=result.text,
                type=result.type,
                occurred_at=result.occurred_start,
                metadata=dict(result.metadata or {}),
            )
            for result in (response.results or [])
        ]
        return dedupe_hits(hits)[:limit]

    async def list_memories(self, account_id: str, limit: int) -> list[MemoryHit]:
        try:
            response = await self._client.alist_memories(bank_id=bank_id_for(account_id), limit=limit)
        except Exception as exc:
            if _status_of(exc) == 404:
                return []  # bank does not exist yet: nothing has been retained
            raise MemoryUnavailableError(f"list failed: {type(exc).__name__}: {exc}") from exc
        return [
            MemoryHit(
                id=item.id,
                text=item.text or "",
                type=item.fact_type,
                occurred_at=item.var_date or None,
                metadata=_stringify(item.metadata),
            )
            for item in response.items
        ]

    async def reset(self, account_id: str) -> None:
        try:
            await self._client.adelete_bank(bank_id=bank_id_for(account_id))
        except Exception as exc:
            if _status_of(exc) == 404:
                return  # already empty
            raise MemoryUnavailableError(f"reset failed: {type(exc).__name__}: {exc}") from exc


MIN_CONTAINMENT_CHARS = 20
SIMILARITY_THRESHOLD = 0.7  # Jaccard overlap of word sets; paraphrases of one fact score ~0.9+


def _fact_key(text: str) -> str:
    """Normalized form of a fact. Drops the '| When: ... | Involving: ...' suffix Hindsight appends."""
    head = text.split(" | ")[0]
    return " ".join(re.findall(r"[a-z0-9]+", head.lower()))


def _same_fact(key_a: str, words_a: set[str], key_b: str, words_b: set[str]) -> bool:
    if key_a == key_b:
        return True
    if min(len(key_a), len(key_b)) >= MIN_CONTAINMENT_CHARS and (key_a in key_b or key_b in key_a):
        return True
    union = words_a | words_b
    return bool(union) and len(words_a & words_b) / len(union) >= SIMILARITY_THRESHOLD


def dedupe_hits(hits: list[MemoryHit]) -> list[MemoryHit]:
    """Collapse repeated facts, keeping the highest-ranked hit for each.

    Hindsight can return one fact several times: as a source fact, inside an observation,
    or reworded by extraction. Two hits are the same fact when their normalized text is equal,
    when one contains the other, or when their word sets overlap strongly. When a later hit
    is the more complete version (longer key), it replaces the earlier one in its position.
    """
    kept: list[tuple[str, set[str], MemoryHit]] = []
    for hit in hits:
        key = _fact_key(hit.text)
        if not key:
            continue
        words = set(key.split())
        match = next(
            (i for i, (k, w, _) in enumerate(kept) if _same_fact(key, words, k, w)),
            None,
        )
        if match is None:
            kept.append((key, words, hit))
        elif len(key) > len(kept[match][0]):
            kept[match] = (key, words, hit)
    return [hit for _, _, hit in kept]


def _stringify(metadata: dict[str, Any] | None) -> dict[str, str]:
    return {str(k): str(v) for k, v in (metadata or {}).items()}
