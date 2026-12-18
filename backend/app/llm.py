"""Groq chat client (OpenAI-compatible) with graceful function-calling fallbacks.

Order of attempts for each model in the chain (primary, then fallback):
  1. Forced function call `record_brief`.
  2. If the tool call is rejected (Groq returns 400 `tool_use_failed`) or its
     arguments do not parse, ask again with plain JSON instructions and parse the text.
  3. If the text is not JSON, keep the plain text as the answer.
Transient failures (timeouts, 429, 5xx) are retried once per request.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass

import httpx

TOPICS = [
    "pricing",
    "competitor",
    "objection",
    "stakeholder",
    "timeline",
    "security",
    "next_step",
    "general",
]

RECORD_BRIEF_TOOL = {
    "type": "function",
    "function": {
        "name": "record_brief",
        "description": "Record the answer to the sales rep and the topic of their question.",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "enum": TOPICS},
                "answer": {"type": "string", "description": "The answer for the rep."},
                "memories_used": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Numbers of the account-history items that informed the answer.",
                },
            },
            "required": ["topic", "answer"],
        },
    },
}

JSON_INSTRUCTIONS = (
    "Reply with only a JSON object of the form "
    '{"topic": one of ' + ", ".join(TOPICS) + ', "answer": "<answer for the rep>", '
    '"memories_used": [<numbers of the history items you used>]}. No other text.'
)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
TOOL_REJECTED_STATUS = {400, 422}


class LLMError(RuntimeError):
    """Every model in the chain failed."""


class _HttpFailure(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Brief:
    topic: str
    answer: str
    memories_used: list[int]
    model: str
    parse_mode: str  # "tool_call" | "json" | "text"


def _json_object(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def parse_brief(content: str | None, tool_arguments: str | None) -> tuple[str, str, list[int], str] | None:
    """Return (topic, answer, memories_used, parse_mode), or None if nothing usable was returned."""
    for raw, mode in ((tool_arguments, "tool_call"), (content, "json")):
        data = _json_object(raw)
        if data and isinstance(data.get("answer"), str) and data["answer"].strip():
            topic = data.get("topic") if data.get("topic") in TOPICS else "general"
            used = data.get("memories_used")
            memories = [i for i in used if isinstance(i, int)] if isinstance(used, list) else []
            return topic, data["answer"].strip(), memories, mode
    if content and content.strip() and not tool_arguments:
        return "general", content.strip(), [], "text"
    return None


class GroqClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout: float,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._http = http or httpx.AsyncClient(timeout=timeout)

    async def complete_brief(self, system: str, user: str, models: list[str]) -> Brief:
        if not self._api_key:
            raise LLMError("GROQ_API_KEY is not set on the server.")
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        failures: list[str] = []
        for model in models:
            for use_tools in (True, False):
                msgs = messages if use_tools else _with_json_instructions(messages)
                try:
                    body = await self._post(model, msgs, use_tools)
                except _HttpFailure as exc:
                    failures.append(f"{model} ({'tools' if use_tools else 'json'}): {exc}")
                    if use_tools and exc.status in TOOL_REJECTED_STATUS:
                        continue  # function calling rejected: retry this model with plain JSON
                    break  # model unavailable or rejected: move to the next model
                message = body["choices"][0]["message"]
                tool_args = None
                tool_calls = message.get("tool_calls") or []
                if tool_calls:
                    tool_args = tool_calls[0].get("function", {}).get("arguments")
                parsed = parse_brief(message.get("content"), tool_args)
                if parsed:
                    topic, answer, memories, mode = parsed
                    return Brief(topic, answer, memories, model=model, parse_mode=mode)
                failures.append(f"{model} ({'tools' if use_tools else 'json'}): empty or unparseable reply")
        raise LLMError("No model returned a usable answer. " + "; ".join(failures))

    async def _post(self, model: str, messages: list[dict], use_tools: bool) -> dict:
        payload: dict = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 900}
        if use_tools:
            payload["tools"] = [RECORD_BRIEF_TOOL]
            payload["tool_choice"] = "required"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        last: _HttpFailure | None = None
        for attempt in range(2):
            try:
                response = await self._http.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                    timeout=self._timeout,
                )
            except httpx.TimeoutException:
                last = _HttpFailure(0, f"timed out after {self._timeout:.0f}s")
            except httpx.HTTPError as exc:
                last = _HttpFailure(0, f"network error: {exc}")
            else:
                if response.status_code == 200:
                    return response.json()
                last = _HttpFailure(response.status_code, _error_text(response))
                if response.status_code not in RETRYABLE_STATUS:
                    raise last
            if attempt == 0:
                await asyncio.sleep(1.0)
        assert last is not None
        raise last


def _with_json_instructions(messages: list[dict]) -> list[dict]:
    system, user = messages[0], messages[1]
    return [
        {"role": "system", "content": f"{system['content']}\n\n{JSON_INSTRUCTIONS}"},
        user,
    ]


def _error_text(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        code = error.get("code") or ""
        message = error.get("message") or response.text[:200]
        return f"HTTP {response.status_code} {code} {message}".strip()
    except ValueError:
        return f"HTTP {response.status_code} {response.text[:200]}"
