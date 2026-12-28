"""Typed, approval-gated action planning and execution journal for JARVIS."""
from __future__ import annotations
import json, sqlite3, threading, uuid
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping

ACTION_LOG_FILE = Path(__file__).parent / "data" / "action_runs.sqlite3"
MAX_ARGUMENT_LENGTH = 4000
SENSITIVE_KEYS = ("token", "secret", "password", "authorization", "api_key", "body", "message", "recipient", "email", "to", "from", "snippet", "subject", "summary", "start", "end", "time_min", "time_max", "question", "event_id")

@dataclass(frozen=True)
class PlannedAction:
    name: str
    description: str
    requires_approval: bool = True
    retry_safe: bool = False

@dataclass(frozen=True)
class ActionPlan:
    action_id: str
    name: str
    description: str
    arguments: Mapping[str, str]
    requires_approval: bool
    retry_safe: bool
    created_at: str

class ActionCancelled(RuntimeError):
    """Raised when an action is cancelled cooperatively."""

class ActionTimeoutError(TimeoutError):
    """Raised when an action exceeds its execution deadline."""

SAFE_ACTIONS = {
    "open_application": PlannedAction("open_application", "Open an allow-listed desktop application", False, False),
    "get_status": PlannedAction("get_status", "Read a local assistant status value", False, True),
    "list_gmail_messages": PlannedAction("list_gmail_messages", "Read recent Gmail message snippets", False, True),
    "list_calendar_events": PlannedAction("list_calendar_events", "Read calendar events in a bounded time window", False, True),
    "send_message": PlannedAction("send_message", "Send a message to an external recipient", True, False),
    "send_whatsapp": PlannedAction("send_whatsapp", "Send a WhatsApp message", True, False),
    "analyze_screen": PlannedAction("analyze_screen", "Capture and analyze the current screen locally", True, False),
    "extract_screen_text": PlannedAction("extract_screen_text", "Capture the screen and extract text locally", True, False),
    "create_calendar_event": PlannedAction("create_calendar_event", "Create or modify a calendar event", True, False),
    "send_email": PlannedAction("send_email", "Send an email", True, False),
    "delete_data": PlannedAction("delete_data", "Delete user data", True, False),
}
_ARGUMENTS = {
    "open_application": {"app"}, "get_status": {"scope"},
    "list_gmail_messages": {"max_results"},
    "list_calendar_events": {"time_min", "time_max", "time_zone"},
    "send_message": {"recipient", "message"},
    "send_whatsapp": {"recipient", "message"},
    "analyze_screen": {"question"},
    "extract_screen_text": set(),
    "create_calendar_event": {"summary", "start", "end"},
    "send_email": {"to", "subject", "body"}, "delete_data": {"target"},
}
_ALLOWED_APPLICATIONS = {"calculator", "notepad", "browser", "settings"}
_ALLOWED_STATUS_SCOPES = {"assistant", "system"}
_ALLOWED_DELETE_TARGETS = {"conversation_history", "all_memories", "single_memory"}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def _database(path: Path):
    connection = sqlite3.connect(path, timeout=10)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def plan_action(name: str) -> PlannedAction:
    try:
        return SAFE_ACTIONS[name]
    except KeyError as exc:
        raise ValueError(f"Unsupported action: {name}") from exc

def authorize(action_name: str, *, user_approved: bool = False) -> bool:
    action = plan_action(action_name)
    return not action.requires_approval or user_approved

def create_action_plan(name: str, arguments: Mapping[str, Any]) -> ActionPlan:
    action = plan_action(name)
    if not isinstance(arguments, Mapping):
        raise TypeError("Action arguments must be a mapping")
    supplied = dict(arguments)
    required = set(_ARGUMENTS[name])
    if name == "delete_data" and supplied.get("target") == "single_memory":
        required.add("key")
    if set(supplied) != required:
        raise ValueError(f"{name} requires exactly these arguments: {', '.join(sorted(required))}")
    for key, value in supplied.items():
        if not isinstance(value, str) or not value.strip() or len(value) > MAX_ARGUMENT_LENGTH:
            raise ValueError(f"Argument '{key}' must be a non-empty string of at most {MAX_ARGUMENT_LENGTH} characters")
        supplied[key] = value.strip()
    if name == "open_application":
        supplied["app"] = supplied["app"].casefold()
        if supplied["app"] not in _ALLOWED_APPLICATIONS:
            raise ValueError("Application is not allow-listed")
    if name == "get_status":
        supplied["scope"] = supplied["scope"].casefold()
        if supplied["scope"] not in _ALLOWED_STATUS_SCOPES:
            raise ValueError("Status scope is not allow-listed")
    if name == "list_gmail_messages":
        try:
            max_results = int(supplied["max_results"])
        except ValueError as exc:
            raise ValueError("max_results must be an integer between 1 and 50") from exc
        if not 1 <= max_results <= 50:
            raise ValueError("max_results must be an integer between 1 and 50")
        supplied["max_results"] = str(max_results)
    if name == "list_calendar_events":
        try:
            start = datetime.fromisoformat(supplied["time_min"])
            end = datetime.fromisoformat(supplied["time_max"])
        except ValueError as exc:
            raise ValueError("Calendar time window must use ISO 8601 date-time values") from exc
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Calendar time window must include an explicit timezone")
        if end <= start:
            raise ValueError("Calendar end time must be later than start time")
        if supplied["time_zone"] not in {"Asia/Colombo", "UTC"}:
            raise ValueError("Calendar timezone is not allow-listed")
    if name == "delete_data" and supplied["target"] not in _ALLOWED_DELETE_TARGETS:
        raise ValueError("Delete target is not allow-listed")
    return ActionPlan(str(uuid.uuid4()), action.name, action.description, MappingProxyType(supplied),
                      action.requires_approval, action.retry_safe, _now())

def _redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): "[REDACTED]" if any(part in str(k).casefold() for part in SENSITIVE_KEYS) else _redact(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)

class ActionJournal:
    """Local SQLite execution history with sensitive fields redacted at rest."""
    def __init__(self, path: str | Path = ACTION_LOG_FILE):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _database(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS action_runs (
                action_id TEXT NOT NULL, attempt INTEGER NOT NULL, name TEXT NOT NULL,
                status TEXT NOT NULL, arguments_json TEXT NOT NULL, result_json TEXT,
                error TEXT, started_at TEXT NOT NULL, finished_at TEXT,
                PRIMARY KEY(action_id, attempt))""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_action_runs_started ON action_runs(started_at)")

    def record(self, plan: ActionPlan, attempt: int, status: str, *, result: Any = None,
               error: str | None = None, started_at: str | None = None,
               finished_at: str | None = None) -> None:
        args_json = json.dumps(_redact(dict(plan.arguments)), ensure_ascii=False)
        result_json = json.dumps(_redact(result), ensure_ascii=False) if result is not None else None
        with _database(self.path) as db:
            db.execute("""INSERT INTO action_runs
                (action_id, attempt, name, status, arguments_json, result_json, error, started_at, finished_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(action_id, attempt) DO UPDATE SET status=excluded.status,
                result_json=excluded.result_json, error=excluded.error, finished_at=excluded.finished_at""",
                (plan.action_id, attempt, plan.name, status, args_json, result_json,
                 (error or "")[:500] if error else None, started_at or _now(), finished_at))

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with _database(self.path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM action_runs ORDER BY started_at DESC, attempt DESC LIMIT ?", (limit,)).fetchall()
        return [{"action_id": r["action_id"], "attempt": r["attempt"], "name": r["name"],
                 "status": r["status"], "arguments": json.loads(r["arguments_json"]),
                 "result": json.loads(r["result_json"]) if r["result_json"] else None,
                 "error": r["error"], "started_at": r["started_at"], "finished_at": r["finished_at"]}
                for r in rows]

def execute_action(plan: ActionPlan,
                   executors: Mapping[str, Callable[[dict[str, str], threading.Event], Any]],
                   *, user_approved: bool = False, retries: int = 0, timeout_seconds: float | None = 30,
                   cancellation: threading.Event | None = None, journal: ActionJournal | None = None) -> Any:
    """Run a registered executor; it must poll cancel_event before irreversible work."""
    if not isinstance(plan, ActionPlan):
        raise TypeError("execute_action requires an ActionPlan")
    plan_action(plan.name)
    if not authorize(plan.name, user_approved=user_approved):
        raise PermissionError(f"Explicit approval is required for {plan.name}")
    if isinstance(retries, bool) or not isinstance(retries, int) or not 0 <= retries <= 3:
        raise ValueError("retries must be between 0 and 3")
    if retries and not plan.retry_safe:
        raise ValueError(f"{plan.name} is not safe to retry")
    if timeout_seconds is not None and (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not 0 < timeout_seconds <= 300):
        raise ValueError("timeout_seconds must be None or greater than 0 and at most 300")
    executor = executors.get(plan.name)
    if not callable(executor):
        raise RuntimeError(f"No executor is registered for {plan.name}")
    journal = journal or ActionJournal()
    cancel_event = cancellation or threading.Event()
    if cancel_event.is_set():
        journal.record(plan, 1, "cancelled", error="Cancelled before execution", started_at=_now(), finished_at=_now())
        raise ActionCancelled("Action was cancelled before execution")
    for attempt in range(1, retries + 2):
        started_at = _now()
        if cancel_event.is_set():
            journal.record(plan, attempt, "cancelled", error="Cancelled before execution", started_at=started_at, finished_at=_now())
            raise ActionCancelled("Action was cancelled before execution")
        journal.record(plan, attempt, "running", started_at=started_at)
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="jarvis-action")
        future = pool.submit(executor, dict(plan.arguments), cancel_event)
        try:
            result = future.result() if timeout_seconds is None else future.result(timeout=timeout_seconds)
            if cancel_event.is_set():
                raise ActionCancelled("Action was cancelled")
            journal.record(plan, attempt, "succeeded", result=result, started_at=started_at, finished_at=_now())
            pool.shutdown(wait=True)
            return result
        except FutureTimeout as error:
            cancel_event.set()
            future.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
            journal.record(plan, attempt, "timed_out", error="Execution deadline exceeded", started_at=started_at, finished_at=_now())
            raise ActionTimeoutError(f"{plan.name} exceeded {timeout_seconds} seconds") from error
        except ActionCancelled:
            cancel_event.set()
            pool.shutdown(wait=True, cancel_futures=True)
            journal.record(plan, attempt, "cancelled", error="Executor observed cancellation", started_at=started_at, finished_at=_now())
            raise
        except Exception as error:
            pool.shutdown(wait=True)
            journal.record(plan, attempt, "failed", error=type(error).__name__, started_at=started_at, finished_at=_now())
            if attempt > retries:
                raise
    raise RuntimeError("Action execution ended unexpectedly")
