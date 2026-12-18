from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.app.memory import HindsightMemory, MemoryHit, MemoryUnavailableError, bank_id_for


class ApiError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


@pytest.fixture
def memory() -> HindsightMemory:
    store = HindsightMemory(base_url="http://hindsight.test", api_key=None, timeout=5)
    store._client = MagicMock()
    store._client.aretain = AsyncMock()
    store._client.arecall = AsyncMock()
    store._client.alist_memories = AsyncMock()
    store._client.adelete_bank = AsyncMock()
    return store


def test_bank_id_is_per_account_and_url_safe():
    assert bank_id_for("northwind-freight") == "deal-northwind-freight"
    assert bank_id_for("a b/c") == "deal-a-b-c"


async def test_retain_sends_bank_metadata_tags_and_timestamp(memory):
    when = datetime(2026, 5, 27, 9, 0, tzinfo=timezone.utc)
    await memory.retain("helix-diagnostics", "Call note", {"topic": "pricing"}, timestamp=when)

    memory._client.aretain.assert_awaited_once_with(
        bank_id="deal-helix-diagnostics",
        content="Call note",
        metadata={"topic": "pricing"},
        timestamp=when,
        tags=["helix-diagnostics"],
    )


async def test_recall_maps_results_and_respects_limit(memory):
    results = [
        SimpleNamespace(id=f"id{i}", text=f"fact {i}", type="world", occurred_start=None,
                        metadata={"topic": "pricing"})
        for i in range(4)
    ]
    memory._client.arecall.return_value = SimpleNamespace(results=results)

    hits = await memory.recall("northwind-freight", "pricing?", limit=2)

    assert [h.id for h in hits] == ["id0", "id1"]
    assert hits[0].metadata == {"topic": "pricing"}
    kwargs = memory._client.arecall.await_args.kwargs
    assert kwargs["bank_id"] == "deal-northwind-freight"
    assert kwargs["query"] == "pricing?"


def _hit(hit_id: str, text: str) -> MemoryHit:
    return MemoryHit(id=hit_id, text=text)


def test_dedupe_drops_same_fact_with_and_without_suffix():
    from backend.app.memory import dedupe_hits

    hits = [
        _hit("a", "Marcus requires a firm pricing quote before the Q2 budget lock. | When: 2026-04-14 | Involving: Marcus"),
        _hit("b", "Marcus requires a firm pricing quote before the Q2 budget lock."),
        _hit("c", "Elena asked for 10% off to match the previous vendor."),
    ]
    kept = dedupe_hits(hits)
    assert [h.id for h in kept] == ["a", "c"]


def test_dedupe_keeps_longer_fact_when_short_one_is_contained():
    from backend.app.memory import dedupe_hits

    hits = [
        _hit("short", "All store rollouts must be completed by October 31, 2026."),
        _hit("long", "All store rollouts must be completed by October 31, 2026; if a rollout slips, keep the old system."),
    ]
    kept = dedupe_hits(hits)
    assert len(kept) == 1
    assert kept[0].id == "long"


def test_dedupe_merges_paraphrases_of_the_same_fact():
    from backend.app.memory import dedupe_hits

    hits = [
        _hit("a", "Marcus Lee requested a 3-year total cost of ownership comparison between the platform and building in-house."),
        _hit("b", "Marcus Lee (CFO) requested a 3-year total cost of ownership comparison between the platform and building in-house."),
        _hit("c", "Marcus is the CFO."),
    ]
    # The longer, more complete wording ("b") replaces the shorter one in its position.
    assert [h.id for h in dedupe_hits(hits)] == ["b", "c"]


def test_dedupe_does_not_merge_distinct_short_facts():
    from backend.app.memory import dedupe_hits

    hits = [_hit("1", "Pricing approval limit is 10%."), _hit("2", "Pilot starts in September.")]
    assert [h.id for h in dedupe_hits(hits)] == ["1", "2"]


async def test_recall_dedupes_before_applying_limit(memory):
    texts = [
        "Marcus requires a firm pricing quote before the Q2 budget lock. | When: 2026-04-14",
        "Marcus requires a firm pricing quote before the Q2 budget lock.",
        "Marcus asked for a 3-year TCO comparison against building in-house.",
        "Marcus wants payment moved to annual in advance.",
    ]
    results = [SimpleNamespace(id=f"id{i}", text=t, type="world", occurred_start=None, metadata={})
               for i, t in enumerate(texts)]
    memory._client.arecall.return_value = SimpleNamespace(results=results)

    hits = await memory.recall("northwind-freight", "what does Marcus want?", limit=2)

    assert [h.id for h in hits] == ["id0", "id2"]


async def test_retain_failure_is_wrapped_as_memory_unavailable(memory):
    memory._client.aretain.side_effect = ConnectionError("refused")
    with pytest.raises(MemoryUnavailableError, match="retain failed"):
        await memory.retain("helix-diagnostics", "x", {})


async def test_reset_treats_missing_bank_as_already_empty(memory):
    memory._client.adelete_bank.side_effect = ApiError(404)
    await memory.reset("brightline-outdoor")  # must not raise
    memory._client.adelete_bank.assert_awaited_once_with(bank_id="deal-brightline-outdoor")


async def test_list_maps_listing_items_to_memory_hits(memory):
    item = SimpleNamespace(
        id="unit-1",
        text="Marcus wants a firm quote.",
        fact_type="world",
        var_date="2026-04-14",
        metadata={"topic": "pricing", "account_id": "northwind-freight"},
    )
    memory._client.alist_memories.return_value = SimpleNamespace(items=[item])

    hits = await memory.list_memories("northwind-freight", 10)

    assert len(hits) == 1
    assert hits[0].id == "unit-1"
    assert hits[0].type == "world"
    assert hits[0].occurred_at == "2026-04-14"
    assert hits[0].metadata == {"topic": "pricing", "account_id": "northwind-freight"}


async def test_list_returns_empty_when_bank_missing(memory):
    memory._client.alist_memories.side_effect = ApiError(404)
    assert await memory.list_memories("brightline-outdoor", 10) == []
