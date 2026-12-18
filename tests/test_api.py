from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app

from tests.fakes import FakeLLM, FakeMemory, hit


@pytest.fixture
def settings() -> Settings:
    return Settings(
        groq_api_key="test-key",
        groq_base_url="https://groq.test/v1",
        model_name="openai/gpt-oss-120b",
        fallback_model_name="qwen/qwen3-32b",
        hindsight_api_key=None,
        hindsight_base_url="http://hindsight.test",
        hindsight_timeout=1,
        llm_timeout=1,
        recall_limit=6,
    )


@pytest.fixture
def client_and_fakes(settings):
    memory = FakeMemory(hits=[hit("Dana wants real-time ETA visibility across 14 terminals.", topic="stakeholder")])
    llm = FakeLLM(answer="Lead with ETA visibility for Dana.", topic="stakeholder", memories_used=[1])
    with TestClient(create_app(memory=memory, llm=llm, settings=settings)) as client:
        yield client, memory, llm


def test_health_reports_configuration_without_leaking_keys(client_and_fakes):
    client, _, _ = client_and_fakes
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["groq_key_configured"] is True
    assert "test-key" not in str(body)


def test_chat_with_memory_returns_answer_recall_and_retention(client_and_fakes):
    client, memory, _ = client_and_fakes
    response = client.post("/api/chat", json={
        "account_id": "northwind-freight",
        "message": "What should I open with on Thursday?",
        "use_memory": True,
    })
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "with_memory"
    assert body["answer"] == "Lead with ETA visibility for Dana."
    assert body["recalled"][0]["text"].startswith("Dana wants")
    assert body["cited"] == [1]
    assert body["retained"]["metadata"]["account_id"] == "northwind-freight"
    assert len(memory.retained) == 1


def test_chat_without_memory_skips_hindsight(client_and_fakes):
    client, memory, _ = client_and_fakes
    body = client.post("/api/chat", json={
        "account_id": "northwind-freight", "message": "Any risks?", "use_memory": False,
    }).json()
    assert body["mode"] == "without_memory"
    assert body["recalled"] == []
    assert memory.recall_calls == [] and memory.retained == []


def test_compare_endpoint_returns_both_answers(client_and_fakes):
    client, _, _ = client_and_fakes
    body = client.post("/api/compare", json={"account_id": "helix-diagnostics", "message": "Discount?"}).json()
    assert body["without_memory"]["mode"] == "without_memory"
    assert body["with_memory"]["mode"] == "with_memory"


@pytest.mark.parametrize("message", ["", "   "])
def test_blank_message_is_rejected_with_validation_error(client_and_fakes, message):
    client, _, _ = client_and_fakes
    response = client.post("/api/chat", json={"account_id": "northwind-freight", "message": message})
    assert response.status_code == 422


def test_message_length_is_capped(client_and_fakes):
    client, _, _ = client_and_fakes
    response = client.post("/api/chat", json={"account_id": "northwind-freight", "message": "x" * 2001})
    assert response.status_code == 422


def test_unknown_account_returns_404(client_and_fakes):
    client, _, _ = client_and_fakes
    response = client.post("/api/chat", json={"account_id": "no-such-account", "message": "hi"})
    assert response.status_code == 404
    assert "Unknown account" in response.json()["detail"]


def test_llm_failure_returns_clear_502(settings):
    memory = FakeMemory()
    llm = FakeLLM(fail=True)
    with TestClient(create_app(memory=memory, llm=llm, settings=settings)) as client:
        response = client.post("/api/chat", json={"account_id": "northwind-freight", "message": "hi"})
    assert response.status_code == 502
    assert "language model could not answer" in response.json()["detail"]


def test_reset_requires_confirmation_then_clears_bank(client_and_fakes):
    client, memory, _ = client_and_fakes
    assert client.post("/api/accounts/northwind-freight/reset", json={"confirm": False}).status_code == 400
    assert memory.reset_calls == []
    response = client.post("/api/accounts/northwind-freight/reset", json={"confirm": True})
    assert response.status_code == 200
    assert memory.reset_calls == ["northwind-freight"]


def test_memory_listing_is_scoped_to_account(client_and_fakes):
    client, _, _ = client_and_fakes
    client.post("/api/chat", json={"account_id": "northwind-freight", "message": "Hello?"})
    body = client.get("/api/accounts/northwind-freight/memory").json()
    assert body["count"] == 1
    assert body["memories"][0]["metadata"]["account_id"] == "northwind-freight"


def test_accounts_endpoint_lists_three_accounts(client_and_fakes):
    client, _, _ = client_and_fakes
    accounts = client.get("/api/accounts").json()
    assert {a["id"] for a in accounts} == {"northwind-freight", "helix-diagnostics", "brightline-outdoor"}
