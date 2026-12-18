"""FastAPI application: API routes, error mapping, and the static frontend."""

from __future__ import annotations

from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .accounts import ACCOUNTS, UnknownAccountError, get_account
from .agent import AgentAnswer, CompareAnswer, DealAgent
from .config import Settings, get_settings
from .llm import GroqClient, LLMError
from .memory import HindsightMemory, MemoryHit, MemoryStore, MemoryUnavailableError

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
MAX_MESSAGE_CHARS = 2000


class ChatRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    use_memory: bool = True

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped


class CompareRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped


def create_app(
    memory: MemoryStore | None = None,
    llm: GroqClient | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Build the app. Tests pass fake memory and LLM objects; production uses the defaults."""
    cfg = settings or get_settings()
    state: dict[str, object] = {}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        state["memory"] = memory or HindsightMemory(
            base_url=cfg.hindsight_base_url,
            api_key=cfg.hindsight_api_key,
            timeout=cfg.hindsight_timeout,
        )
        state["llm"] = llm or GroqClient(
            api_key=cfg.groq_api_key,
            base_url=cfg.groq_base_url,
            timeout=cfg.llm_timeout,
        )
        state["agent"] = DealAgent(
            memory=state["memory"],  # type: ignore[arg-type]
            llm=state["llm"],  # type: ignore[arg-type]
            models=[cfg.model_name, cfg.fallback_model_name],
            recall_limit=cfg.recall_limit,
        )
        yield

    app = FastAPI(title="Deal Intel Agent", version="1.0.0", lifespan=lifespan)

    def agent() -> DealAgent:
        return state["agent"]  # type: ignore[return-value]

    def store() -> MemoryStore:
        return state["memory"]  # type: ignore[return-value]

    @app.exception_handler(UnknownAccountError)
    async def _unknown_account(_: Request, exc: UnknownAccountError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": f"Unknown account: {exc.args[0]}"})

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"detail": f"The language model could not answer. {exc}"},
        )

    @app.exception_handler(MemoryUnavailableError)
    async def _memory_error(_: Request, exc: MemoryUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": f"Hindsight memory is unavailable. Check HINDSIGHT_BASE_URL. {exc}"},
        )

    @app.get("/health")
    async def health() -> dict[str, object]:
        return {
            "status": "ok",
            "groq_key_configured": bool(cfg.groq_api_key),
            "hindsight_key_configured": bool(cfg.hindsight_api_key),
            "models": [cfg.model_name, cfg.fallback_model_name],
            "accounts": len(ACCOUNTS),
        }

    @app.get("/api/accounts")
    async def list_accounts() -> list[dict[str, object]]:
        return [
            {
                "id": a.id,
                "name": a.name,
                "industry": a.industry,
                "stage": a.stage,
                "deal_value_usd": a.deal_value_usd,
                "term": a.term,
                "rep": a.rep,
                "close_date": a.close_date,
                "competitor": a.competitor,
                "stakeholders": a.stakeholders,
            }
            for a in ACCOUNTS
        ]

    @app.post("/api/chat", response_model=AgentAnswer)
    async def chat(payload: ChatRequest) -> AgentAnswer:
        get_account(payload.account_id)
        return await agent().ask(payload.account_id, payload.message, use_memory=payload.use_memory)

    @app.post("/api/compare", response_model=CompareAnswer)
    async def compare(payload: CompareRequest) -> CompareAnswer:
        get_account(payload.account_id)
        return await agent().compare(payload.account_id, payload.message)

    @app.get("/api/accounts/{account_id}/memory")
    async def retained_memory(account_id: str, limit: int = 50) -> dict[str, object]:
        get_account(account_id)
        limit = max(1, min(limit, 200))
        hits: list[MemoryHit] = await store().list_memories(account_id, limit)
        return {
            "account_id": account_id,
            "count": len(hits),
            "memories": [
                {
                    "id": h.id,
                    "text": h.text,
                    "type": h.type,
                    "occurred_at": h.occurred_at,
                    "metadata": h.metadata,
                }
                for h in hits
            ],
        }

    @app.post("/api/accounts/{account_id}/reset")
    async def reset_memory(account_id: str, confirm: bool = Body(..., embed=True)) -> dict[str, object]:
        get_account(account_id)
        if not confirm:
            raise HTTPException(status_code=400, detail="Reset must be confirmed with confirm=true.")
        await store().reset(account_id)
        return {"account_id": account_id, "status": "reset"}

    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

    return app


app = create_app()
