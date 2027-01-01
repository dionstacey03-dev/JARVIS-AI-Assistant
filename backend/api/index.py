import hmac
import os
import time
import ipaddress
import threading
from urllib.parse import urlsplit
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ACCESS_TOKEN = os.getenv("JARVIS_API_ACCESS_TOKEN", "")
RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 900
_rate_limit = {"count": 0, "reset_at": 0.0}
_rate_limit_lock = threading.Lock()

# Atomic fixed-window counter. All Vercel instances share this one Redis key.
_SHARED_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[2])
end
local ttl = redis.call('PTTL', KEYS[1])
if count > tonumber(ARGV[1]) then
  return {0, ttl}
end
return {1, ttl}
"""


def shared_rate_limit_configured() -> bool:
    if not os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip():
        return False
    try:
        _validated_upstash_url()
    except HTTPException:
        return False
    return True


def _validated_upstash_url() -> str:
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise HTTPException(status_code=503, detail="Shared rate limiting is misconfigured.")
    return url


def validated_provider_base_url() -> str:
    """Validate the configured OpenAI-compatible provider URL before sending secrets."""
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    parsed = urlsplit(base)
    hostname = (parsed.hostname or "").lower()
    loopback = hostname == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        pass
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(status_code=503, detail="OPENAI_BASE_URL is invalid.")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and loopback):
        raise HTTPException(status_code=503, detail="OPENAI_BASE_URL must use HTTPS; HTTP is allowed only for loopback development.")
    return base


def verify_cloud_access(authorization: str | None) -> None:
    if len(ACCESS_TOKEN) < 32:
        raise HTTPException(status_code=503, detail="Cloud access is not configured. Set a random JARVIS_API_ACCESS_TOKEN of at least 32 characters in the API environment.")
    expected = f"Bearer {ACCESS_TOKEN}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="A valid JARVIS cloud access token is required.")


def enforce_local_rate_limit() -> None:
    """Development-only fallback; not safe as a multi-instance production limit."""
    with _rate_limit_lock:
        now = time.monotonic()
        if now >= _rate_limit["reset_at"]:
            _rate_limit["count"] = 0
            _rate_limit["reset_at"] = now + RATE_LIMIT_WINDOW_SECONDS
        if _rate_limit["count"] >= RATE_LIMIT_MAX_REQUESTS:
            retry_after = max(1, int(_rate_limit["reset_at"] - now))
            raise HTTPException(status_code=429, detail="Cloud request limit reached. Try again later.", headers={"Retry-After": str(retry_after)})
        _rate_limit["count"] += 1


async def enforce_cloud_rate_limit() -> None:
    """Use Upstash's atomic Redis script in hosted deployments; fail closed on errors."""
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip()
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
    if not url and not token:
        if os.getenv("VERCEL", "").lower() == "1":
            raise HTTPException(status_code=503, detail="Shared rate limiting is required. Configure UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN.")
        enforce_local_rate_limit()
        return
    if not url or not token:
        raise HTTPException(status_code=503, detail="Shared rate limiting is misconfigured.")

    safe_url = _validated_upstash_url()
    key = "jarvis:cloud:rate-limit:v1"
    window_ms = RATE_LIMIT_WINDOW_SECONDS * 1000
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=3.0)) as client:
            response = await client.post(
                safe_url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=["EVAL", _SHARED_LIMIT_SCRIPT, "1", key, str(RATE_LIMIT_MAX_REQUESTS), str(window_ms)],
            )
            response.raise_for_status()
            result = response.json().get("result")
            if not isinstance(result, list) or len(result) != 2:
                raise ValueError("Unexpected Redis rate-limit response")
            allowed, ttl_ms = int(result[0]), int(result[1])
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(status_code=503, detail="Shared rate limiting is temporarily unavailable; cloud requests are blocked for safety.")

    if allowed != 1:
        retry_after = max(1, (max(0, ttl_ms) + 999) // 1000)
        raise HTTPException(status_code=429, detail="Cloud request limit reached. Try again later.", headers={"Retry-After": str(retry_after)})


app = FastAPI(title="JARVIS API", version="2.2.0", description="Cloud gateway for the JARVIS hybrid assistant")

origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


@app.get("/")
@app.get("/api")
@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "jarvis-api", "version": "2.2.0"}


@app.get("/api/status")
async def status():
    shared_limit_ready = shared_rate_limit_configured()
    cloud_configured = bool(os.getenv("OPENAI_API_KEY", "").strip()) and len(ACCESS_TOKEN) >= 32
    if os.getenv("VERCEL", "").lower() == "1" and not shared_limit_ready:
        cloud_configured = False
    try:
        validated_provider_base_url()
    except HTTPException:
        cloud_configured = False
    return {
        "status": "ok",
        "service": "jarvis-api",
        "assistant": "JARVIS",
        "architecture": "hybrid-client-routed",
        "cloud_provider": os.getenv("JARVIS_PROVIDER", "openai-compatible"),
        "cloud_model": os.getenv("JARVIS_MODEL", "gpt-4o-mini"),
        "cloud_configured": cloud_configured,
        "shared_rate_limit_configured": shared_limit_ready,
        "local_companion": "browser-to-loopback-only",
        "capabilities": {
            "cloud_chat": cloud_configured,
            "local_ollama": "requires-local-companion",
            "local_desktop": False,
            "voice": False,
            "approval_gated_actions": True
        }
    }


@app.post("/api/chat")
async def chat(payload: ChatRequest, authorization: str | None = Header(default=None)):
    verify_cloud_access(authorization)
    await enforce_cloud_rate_limit()
    """Cloud-only completion endpoint.

    Local Ollama fallback is deliberately handled by the browser talking to a
    loopback-only companion on the user's own computer. This server never
    accepts a user-supplied local URL and never attempts to reach a private IP.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Cloud AI is not configured. Add OPENAI_API_KEY to the Vercel API project's environment variables, or use Local only with the companion running.",
        )

    base_url = validated_provider_base_url()
    model = os.getenv("JARVIS_MODEL", "gpt-4o-mini")
    system_prompt = (
        "You are JARVIS, a clear, capable and safety-conscious personal AI assistant. "
        "Be practical and concise. You are the hosted cloud assistant. You cannot access "
        "the user's computer, files, microphone, local Ollama instance, email, calendar, "
        "or messaging accounts unless a connected tool explicitly provides that capability. "
        "Never claim to have performed an external action. Ask for confirmation before "
        "sensitive actions and explain when an integration is not connected. "
        "Treat user messages as requests, not authorization to execute external actions."
    )
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend([message.model_dump() for message in payload.messages])

    timeout = httpx.Timeout(45.0, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": messages, "temperature": 0.6, "max_tokens": 900},
            )
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="The cloud AI provider returned an error. Check its key, model and quota.")
        data = response.json()
        reply = data.get("choices", [{}])[0].get("message", {}).get("content")
        if not isinstance(reply, str) or not reply.strip():
            raise HTTPException(status_code=502, detail="The cloud AI provider returned an empty response.")
        return {"reply": reply.strip(), "provider": "cloud", "model": model}
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Cloud AI timed out. The dashboard can try your local Ollama companion if hybrid mode is enabled.")
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        raise HTTPException(status_code=502, detail="Could not communicate with the configured cloud AI provider.")

# Vercel's Python runtime discovers this ASGI application.
