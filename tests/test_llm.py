from __future__ import annotations

import json

import httpx
import pytest

from backend.app.llm import GroqClient, LLMError, parse_brief


def _completion(content: str | None = None, tool_args: str | None = None) -> dict:
    message: dict = {"role": "assistant", "content": content}
    if tool_args is not None:
        message["tool_calls"] = [{"id": "c1", "type": "function",
                                  "function": {"name": "record_brief", "arguments": tool_args}}]
    return {"choices": [{"message": message}]}


def test_parse_prefers_tool_arguments():
    parsed = parse_brief(None, json.dumps({"topic": "competitor", "answer": "Match RouteGrid.", "memories_used": [2]}))
    assert parsed == ("competitor", "Match RouteGrid.", [2], "tool_call")


def test_parse_extracts_json_embedded_in_text():
    content = 'Here you go:\n```json\n{"topic": "timeline", "answer": "Phase the rollout.", "memories_used": []}\n```'
    assert parse_brief(content, None) == ("timeline", "Phase the rollout.", [], "json")


def test_parse_keeps_plain_text_and_maps_unknown_topic_to_general():
    assert parse_brief("Call Marcus first.", None) == ("general", "Call Marcus first.", [], "text")
    topic, _, _, _ = parse_brief('{"topic": "gossip", "answer": "x"}', None)
    assert topic == "general"


async def test_falls_back_to_plain_json_when_tool_call_is_rejected():
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen.append(payload)
        if "tools" in payload:
            return httpx.Response(400, json={"error": {"code": "tool_use_failed", "message": "bad call"}})
        return httpx.Response(200, json=_completion(content='{"topic": "pricing", "answer": "Offer 12%.", "memories_used": [1]}'))

    client = GroqClient("key", "https://groq.test/v1", 5, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    brief = await client.complete_brief("sys", "user", ["primary-model"])

    assert brief.answer == "Offer 12%."
    assert brief.parse_mode == "json"
    assert brief.model == "primary-model"
    assert "tools" in seen[0] and "tools" not in seen[1]
    assert "JSON" in seen[1]["messages"][0]["content"]


async def test_uses_fallback_model_after_repeated_server_errors(monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr("backend.app.llm.asyncio.sleep", no_sleep)
    models_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        models_seen.append(payload["model"])
        if payload["model"] == "primary":
            return httpx.Response(503, json={"error": {"message": "overloaded"}})
        return httpx.Response(200, json=_completion(tool_args=json.dumps({"topic": "general", "answer": "From fallback."})))

    client = GroqClient("key", "https://groq.test/v1", 5, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    brief = await client.complete_brief("sys", "user", ["primary", "fallback"])

    assert brief.model == "fallback"
    assert brief.answer == "From fallback."
    assert models_seen.count("primary") == 2  # one retry before giving up on the primary


async def test_raises_clear_error_when_every_model_fails():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    client = GroqClient("bad", "https://groq.test/v1", 5, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with pytest.raises(LLMError, match="invalid key"):
        await client.complete_brief("sys", "user", ["primary", "fallback"])


async def test_missing_api_key_fails_fast():
    client = GroqClient("", "https://groq.test/v1", 5)
    with pytest.raises(LLMError, match="GROQ_API_KEY is not set"):
        await client.complete_brief("sys", "user", ["primary"])
