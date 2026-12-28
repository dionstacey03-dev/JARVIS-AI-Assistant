"""Loopback-only JARVIS bridge to a local Ollama instance.

Run with: uvicorn app:app --host 127.0.0.1 --port 8765
Never bind this service to 0.0.0.0 or expose it through a tunnel.
"""
import hmac
import os
import ipaddress
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

TOKEN = os.getenv("JARVIS_COMPANION_TOKEN", "")
_DEFAULT_ACTION_LOG = Path(__file__).resolve().parents[1] / "data" / "action_runs.sqlite3"
ACTION_LOG_PATH = Path(os.getenv("JARVIS_ACTION_LOG_FILE", str(_DEFAULT_ACTION_LOG))).expanduser().resolve()
def validate_ollama_base_url(value: str) -> str:
    """Accept only HTTP endpoints on the local loopback interface."""
    parsed = urlsplit(value.strip().rstrip("/"))
    hostname = (parsed.hostname or "").lower()
    is_loopback = hostname == "localhost"
    try:
        is_loopback = is_loopback or ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        pass
    if parsed.scheme != "http" or not is_loopback or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("OLLAMA_BASE_URL must be an HTTP loopback URL (localhost or a loopback IP).")
    return value.strip().rstrip("/")


OLLAMA_BASE_URL = validate_ollama_base_url(os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3:latest")
DEFAULT_DASHBOARD_ORIGINS = (
    "https://jarvis-dashboard-three-xi.vercel.app",
    "https://jarvis-dashboard-dionstacey03-9459.vercel.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
ALLOWED_ORIGINS = [
    value.strip()
    for value in os.getenv(
        "JARVIS_DASHBOARD_ORIGINS",
        ",".join(DEFAULT_DASHBOARD_ORIGINS),
    ).split(",")
    if value.strip()
]

app = FastAPI(title="JARVIS Local Companion", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.middleware("http")
async def local_only_and_private_network(request: Request, call_next):
    # Defense in depth: reject any request not originating on this computer.
    peer = request.client.host if request.client else ""
    try:
        if not ipaddress.ip_address(peer).is_loopback:
            raise HTTPException(status_code=403, detail="Local companion accepts loopback connections only.")
    except ValueError:
        raise HTTPException(status_code=403, detail="Invalid local connection.")
    response = await call_next(request)
    # Required by browsers that enforce Private Network Access for HTTPS -> loopback.
    if request.headers.get("access-control-request-private-network", "").lower() == "true":
        origin = request.headers.get("origin", "")
        if origin in ALLOWED_ORIGINS:
            response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)

class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)

def require_token(authorization: str | None):
    if not TOKEN or len(TOKEN) < 32:
        raise HTTPException(status_code=503, detail="Set a companion token of at least 32 characters in the local .env file.")
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not hmac.compare_digest(supplied, TOKEN):
        raise HTTPException(status_code=401, detail="Local companion pairing token is invalid.")

@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "jarvis-local-companion", "model": OLLAMA_MODEL}

_SENSITIVE_HISTORY_KEYS = (
    "token", "secret", "password", "authorization", "api_key", "body",
    "message", "recipient", "email", "to", "subject", "summary",
    "start", "end", "time_min", "time_max", "from", "snippet", "question", "event_id",
)


def _redact_history_value(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if any(part in str(key).casefold() for part in _SENSITIVE_HISTORY_KEYS)
            else _redact_history_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_history_value(item) for item in value]
    return value


def read_action_history(limit: int = 50) -> list[dict]:
    """Read the local redacted action journal without creating or modifying it."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
    if not ACTION_LOG_PATH.is_file():
        return []
    try:
        with closing(sqlite3.connect(f"file:{ACTION_LOG_PATH.as_posix()}?mode=ro", uri=True, timeout=3)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT action_id, attempt, name, status, arguments_json, result_json, error, started_at, finished_at "
                "FROM action_runs ORDER BY started_at DESC, attempt DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{
            "action_id": row["action_id"],
            "attempt": row["attempt"],
            "name": row["name"],
            "status": row["status"],
            "arguments": _redact_history_value(json.loads(row["arguments_json"])),
            "result": _redact_history_value(json.loads(row["result_json"])) if row["result_json"] else None,
            "error": "Execution failed" if row["error"] else None,
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        } for row in rows]
    except (sqlite3.Error, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="Local action history is unavailable.")


@app.get("/api/actions/history")
async def action_history(limit: int = 50, authorization: str | None = Header(default=None)):
    require_token(authorization)
    return {"actions": read_action_history(limit)}


@app.post("/api/chat")
async def chat(payload: ChatRequest, authorization: str | None = Header(default=None)):
    require_token(authorization)
    messages = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in payload.messages
    ]
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=3.0)) as client:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/chat",
                json={"model": OLLAMA_MODEL, "messages": messages, "stream": False},
            )
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="Ollama returned an error. Check that the selected model is installed.")
        data = response.json()
        reply = data.get("message", {}).get("content")
        if not isinstance(reply, str) or not reply.strip():
            raise HTTPException(status_code=502, detail="Ollama returned an empty response.")
        return {"reply": reply.strip(), "provider": "ollama-local", "model": OLLAMA_MODEL}
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Local Ollama took too long to respond.")
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(status_code=503, detail="Cannot reach Ollama at the configured local address.")

# Bind only to 127.0.0.1. Do not change this to 0.0.0.0.
