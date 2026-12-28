"""Application entry point and command orchestration for JARVIS."""

from __future__ import annotations

# Load local secrets/config before importing modules that read environment variables.
try:
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)
except ImportError:
    pass

import argparse
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aliases import create_alias, load_aliases, remove_alias
from memory import forget, get_all_memories, get_memory_records, recall, remember, save_memory, search_memories
from conversation import clear_history, load_history



EXIT_COMMANDS = {"exit", "quit", "goodbye", "shut down jarvis"}


def execute(command: str):
    """Lazy wrapper for built-in commands so diagnostics can load without desktop deps."""
    from commands import execute as command_executor
    return command_executor(command)
CLEAR_HISTORY_CONFIRMATION = "confirm clear conversation history"
_pending_clear_history = False


def handle_conversation_command(command: str) -> str | None:
    """Show or clear local conversation history with explicit confirmation."""
    global _pending_clear_history
    normalized = command.casefold().strip()

    if _pending_clear_history:
        _pending_clear_history = False
        if normalized == CLEAR_HISTORY_CONFIRMATION:
            clear_history()
            return "Local conversation history has been cleared."
        if normalized in {"cancel", "cancel clearing history", "no"}:
            return "Conversation history deletion cancelled."

    if normalized in {
        "show recent conversation",
        "show conversation history",
        "view conversation history",
        "what was our recent conversation",
    }:
        history = load_history()
        if not history:
            return "There is no saved conversation history."
        recent = history[-10:]
        lines = [
            f"{item['role'].title()}: {item['content'][:500]}"
            for item in recent
        ]
        return "Recent local conversation history:\n" + "\n".join(lines)

    if normalized in {
        "clear conversation history",
        "delete conversation history",
        "forget our conversation",
    }:
        _pending_clear_history = True
        return (
            "This will clear saved conversation history only; saved memories will remain. "
            "Nothing has been deleted yet. To confirm, say: "
            f"{CLEAR_HISTORY_CONFIRMATION}. Say 'cancel' or send another command to cancel."
        )

    return None

CLEAR_CONFIRMATION = "confirm delete all memories"
CLEAR_CANCELLATION = {"cancel", "cancel memory deletion", "no"}
_pending_clear_memories = False


def handle_memory_command(command: str) -> str | None:
    """Handle explicit save, recall, and privacy-control requests."""
    global _pending_clear_memories
    normalized = command.casefold().strip()

    # The delete-all confirmation is deliberately valid for one request only.
    if _pending_clear_memories:
        _pending_clear_memories = False
        if normalized == CLEAR_CONFIRMATION:
            save_memory({})
            return "All saved memories have been deleted."
        if normalized in CLEAR_CANCELLATION:
            return "Memory deletion cancelled. Your saved memories are unchanged."

    if normalized in {"forget all memories", "delete all memories", "clear all memories"}:
        _pending_clear_memories = True
        return (
            "This will delete every saved memory. Nothing has been deleted yet. "
            f"To confirm, say: {CLEAR_CONFIRMATION}. "
            "Say 'cancel' or give another command to cancel."
        )

    if normalized in {"forget my name", "delete my name"}:
        removed = forget("name")
        return "I have forgotten your name." if removed else "I do not have your name saved."

    if normalized in {
        "forget what i asked you to remember",
        "forget what you asked me to remember",
        "forget my last memory",
        "delete my last memory",
    }:
        removed = forget("last_memory")
        return (
            "I have forgotten that saved memory."
            if removed
            else "I do not have that memory saved."
        )

    for category in ("fact", "preference", "task", "conversation_summary"):
        prefix = f"remember {category}:"
        if normalized.startswith(prefix):
            definition = command.strip()[len(prefix):].strip()
            if "=" not in definition:
                return f"Use: remember {category}: key = value"
            key, value = definition.split("=", 1)
            if not key.strip() or not value.strip():
                return "Please provide both a memory key and value."
            remember(key.strip(), value.strip(), category=category, source="explicit_user")
            return f"Saved {category} '{key.strip()}' locally."

    if normalized.startswith("forget memory "):
        key = command.strip()[len("forget memory "):].strip()
        if not key:
            return "Please provide the memory key to delete."
        return f"Deleted memory '{key}'." if forget(key) else f"I couldn't find memory '{key}'."

    if normalized.startswith("edit memory "):
        definition = command.strip()[len("edit memory "):].strip()
        if "=" not in definition:
            return "Use: edit memory key = new value"
        key, value = definition.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or not value:
            return "Please provide both a memory key and its new value."
        existing = next((item for item in get_memory_records() if item["key"] == key), None)
        if existing is None:
            return f"I couldn't find memory '{key}'."
        remember(key, value, category=existing["category"], source="explicit_user", expires_at=existing["expires_at"])
        return f"Updated memory '{key}' locally."

    if normalized.startswith("search memories for "):
        query = command.strip()[len("search memories for "):].strip()
        matches = search_memories(query)
        if not matches:
            return "I couldn't find any matching saved memories."
        lines = [f"{item['key']} ({item['category']}): {item['value']}" for item in matches]
        return "Matching local memories:\n" + "\n".join(lines)

    if normalized.startswith("my name is "):
        name = command.strip()[len("my name is "):].strip()
        if not name:
            return "I did not catch your name. Please try again."
        remember("name", name)
        return f"Understood. I will remember that your name is {name}."

    if normalized.startswith("remember that "):
        information = command.strip()[len("remember that "):].strip()
        if not information:
            return "What would you like me to remember?"
        remember("last_memory", information)
        return f"Understood. I will remember that {information}."

    if normalized in {"what is my name", "what's my name", "who am i"}:
        name = recall("name")
        return f"Your name is {name}." if name else "I do not know your name yet."

    if normalized in {"what did i ask you to remember", "what did i tell you to remember"}:
        memory = recall("last_memory")
        return (
            f"You asked me to remember that {memory}."
            if memory
            else "You haven't asked me to remember anything yet."
        )

    if normalized in {"what do you remember", "show my memories", "list my memories"}:
        memories = get_all_memories()
        if not memories:
            return "I do not have any saved memories."
        lines = [f"{key}: {value}" for key, value in sorted(memories.items())]
        return "Here are your saved memories:\n" + "\n".join(lines)

    return None


_pending_google_action: dict | None = None


def _execute_approved_action(action_name: str, arguments: dict) -> object:
    """Run a confirmed action through the allow-listed executor registry and local journal."""
    from action_executors import build_default_executors
    from orchestrator import create_action_plan, execute_action
    plan = create_action_plan(action_name, arguments)
    # External APIs apply their own bounded HTTP timeouts. Avoid abandoning an in-flight
    # irreversible request at the orchestration thread timeout boundary.
    return execute_action(plan, build_default_executors(), user_approved=True, timeout_seconds=None)


def handle_google_command(command: str) -> str | None:
    """Handle local Google account commands with one-turn, exact-detail approvals."""
    global _pending_google_action
    normalized = command.casefold().strip()

    if _pending_google_action is not None:
        pending = _pending_google_action
        _pending_google_action = None
        if normalized == "cancel":
            return "The pending Google action was cancelled."
        if pending["kind"] == "send_email" and normalized == "confirm send email":
            result = _execute_approved_action("send_email", {
                "to": pending["to"], "subject": pending["subject"], "body": pending["body"]
            })
            return f"Email sent. Message ID: {result.get('message_id', 'unknown')}."
        if pending["kind"] == "screen_analysis" and normalized == "confirm screen analysis":
            return _execute_approved_action("analyze_screen", {
                "question": "Describe the visible application, main content, and relevant on-screen text."
            })
        if pending["kind"] == "screen_ocr" and normalized == "confirm screen ocr":
            return _execute_approved_action("extract_screen_text", {})

        if pending["kind"] == "send_whatsapp" and normalized == "confirm send whatsapp":
            result = _execute_approved_action("send_whatsapp", {
                "recipient": pending["to"], "message": pending["message"]
            })
            return "WhatsApp message sent." if result.get("status") == "sent" else "WhatsApp message status: unknown."

        if pending["kind"] == "create_event" and normalized == "confirm create calendar event":
            result = _execute_approved_action("create_calendar_event", {
                "summary": pending["summary"], "start": pending["start"], "end": pending["end"]
            })
            return f"Calendar event created. Event ID: {result.get('event_id', 'unknown')}."
        # Any other next command expires the pending approval before normal routing.

    if normalized in {"confirm send email", "confirm create calendar event", "confirm send whatsapp", "confirm screen analysis", "confirm screen ocr"}:
        return "There is no matching action awaiting approval."

    if normalized.startswith("ask using memory:"):
        question = command.strip()[len("ask using memory:"):].strip()
        if not question:
            return "Use: ask using memory: your question"
        from ai import ask_ai_with_memory
        return ask_ai_with_memory(question)

    if normalized in {"connect gmail", "connect google mail"}:
        from google_integrations import connect_google
        return connect_google("gmail")

    if normalized in {"connect calendar", "connect google calendar"}:
        from google_integrations import connect_google
        return connect_google("calendar")

    if normalized in {"disconnect gmail", "disconnect google mail"}:
        from google_integrations import disconnect_google
        return "Gmail authorization removed." if disconnect_google("gmail") else "Gmail is not connected."

    if normalized in {"disconnect calendar", "disconnect google calendar"}:
        from google_integrations import disconnect_google
        return "Calendar authorization removed." if disconnect_google("calendar") else "Calendar is not connected."

    if normalized in {"google status", "gmail status", "calendar status", "show google integration status"}:
        from integrations import integration_status
        status = integration_status()
        if normalized == "gmail status":
            return f"Gmail: {status['gmail']}."
        if normalized == "calendar status":
            return f"Google Calendar: {status['calendar']}."
        return f"Gmail: {status['gmail']}. Google Calendar: {status['calendar']}."

    if normalized in {"verify integrations", "verify google and whatsapp", "test integrations"}:
        from integrations import verify_external_integrations
        status = verify_external_integrations()
        return (
            "Live integration checks (read-only): "
            f"Gmail: {status['gmail']}; "
            f"Google Calendar: {status['calendar']}; "
            f"WhatsApp: {status['whatsapp']}. "
            "No messages were sent and no calendar events were created."
        )

    if normalized in {"check email", "check my email", "show recent emails", "list recent emails"}:
        messages = _execute_approved_action("list_gmail_messages", {"max_results": "10"})
        if not messages:
            return "No Gmail messages were found."
        lines = [
            f"{item.get('subject') or '(no subject)'} — {item.get('from') or 'unknown sender'}: {item.get('snippet', '')}"
            for item in messages
        ]
        return "Recent Gmail messages (snippets only):\n" + "\n".join(lines)

    if normalized in {"upcoming calendar events", "show my calendar", "check my calendar"}:
        start = datetime.now(ZoneInfo("Asia/Colombo"))
        end = start + timedelta(days=7)
        events = _execute_approved_action("list_calendar_events", {
            "time_min": start.isoformat(),
            "time_max": end.isoformat(),
            "time_zone": "Asia/Colombo",
        })
        if not events:
            return "No upcoming calendar events were found for the next seven days."
        lines = [f"{item.get('start', '')} — {item.get('summary') or '(no title)'}" for item in events]
        return "Upcoming calendar events (next seven days):\n" + "\n".join(lines)

    if normalized in {"analyze my screen", "analyze screen", "what is on my screen"}:
        _pending_google_action = {"kind": "screen_analysis"}
        return (
            "I can capture your current screen once and analyze it using your local Ollama model. "
            "The screenshot is temporary and deleted after analysis. Nothing has been captured. "
            "To approve this capture, say 'confirm screen analysis'. Say 'cancel' to discard."
        )

    if normalized in {"read my screen", "extract text from my screen", "ocr my screen"}:
        _pending_google_action = {"kind": "screen_ocr"}
        return (
            "I can capture your current screen once and extract text locally with Tesseract OCR. "
            "The screenshot is temporary and deleted afterward. Nothing has been captured. "
            "To approve this capture, say 'confirm screen OCR'. Say 'cancel' to discard."
        )

    whatsapp_match = re.fullmatch(
        r"send whatsapp to (\+?\d{8,15}) message (.+)", command.strip(), flags=re.IGNORECASE
    )
    if whatsapp_match:
        recipient, message = (part.strip() for part in whatsapp_match.groups())
        _pending_google_action = {"kind": "send_whatsapp", "to": recipient, "message": message}
        return (
            f"Review this WhatsApp message before sending.\nTo: {recipient}\nMessage: {message}\n"
            "Nothing has been sent. To approve these exact details, say 'confirm send whatsapp'. Say 'cancel' to discard."
        )

    if normalized.startswith("send whatsapp"):
        return "Use: send whatsapp to +94771234567 message Your message text"

    email_match = re.fullmatch(
        r"send email to (\S+) subject (.+?) body (.+)", command.strip(), flags=re.IGNORECASE
    )
    if email_match:
        recipient, subject, body = (part.strip() for part in email_match.groups())
        if not recipient or not subject or not body:
            return "Use: send email to address@example.com subject Subject text body Message text"
        _pending_google_action = {
            "kind": "send_email", "to": recipient, "subject": subject, "body": body
        }
        return (
            f"Review this email before sending.\nTo: {recipient}\nSubject: {subject}\nBody: {body}\n"
            "Nothing has been sent. To approve these exact details, say 'confirm send email'. Say 'cancel' to discard."
        )

    if normalized.startswith("send email"):
        return "Use: send email to address@example.com subject Subject text body Message text"

    event_match = re.fullmatch(
        r"create calendar event (.+?) start (\S+) end (\S+)", command.strip(), flags=re.IGNORECASE
    )
    if event_match:
        summary, start, end = (part.strip() for part in event_match.groups())
        _pending_google_action = {
            "kind": "create_event", "summary": summary, "start": start, "end": end
        }
        return (
            f"Review this calendar event before creating it.\nTitle: {summary}\nStart: {start} (Asia/Colombo)\n"
            f"End: {end} (Asia/Colombo)\nNothing has been created. To approve these exact details, "
            "say 'confirm create calendar event'. Say 'cancel' to discard."
        )

    if normalized.startswith("create calendar event"):
        return "Use: create calendar event Title start 2026-12-28T10:00 end 2026-12-28T11:00"

    return None


def process_command(command: str) -> tuple[str, bool]:
    """Process one user request and return (response, should_exit)."""
    text = (command or "").strip()
    if not text:
        return "Please enter a request.", False

    normalized = text.casefold()
    if normalized in EXIT_COMMANDS:
        return "Goodbye. JARVIS is shutting down.", True

    try:
        google_response = handle_google_command(text)
        if google_response is not None:
            return google_response, False

        conversation_response = handle_conversation_command(text)
        if conversation_response is not None:
            return conversation_response, False

        memory_response = handle_memory_command(text)
        if memory_response is not None:
            return memory_response, False

        if normalized.startswith("create alias ") and " for " in normalized:
            definition = text[len("create alias "):]
            alias_name, target = definition.split(" for ", 1)
            _, message = create_alias(alias_name, target)
            return message, False

        if normalized.startswith("remove alias "):
            alias_name = text[len("remove alias "):].strip()
            if remove_alias(alias_name):
                return f"Removed alias '{alias_name}'.", False
            return f"I couldn't find the alias '{alias_name}'.", False

        if normalized in {"list aliases", "show aliases"}:
            aliases = load_aliases()
            if not aliases:
                return "You haven't created any command aliases yet.", False
            lines = [f"{name} -> {target}" for name, target in sorted(aliases.items())]
            return "Your command aliases are: " + "; ".join(lines), False

        command_response = execute(text)
        if command_response is not None:
            return command_response, False

        # Import lazily so basic commands remain available if Ollama
        # has not yet been installed or configured.
        from ai import ask_ai

        return ask_ai(text), False
    except Exception as error:
        print(f"Command processing error: {error}")
        return (
            "I ran into a problem while processing that request. "
            "Please check the JARVIS setup and try again.",
            False,
        )


def run_voice_mode() -> None:
    """Run the hands-free wake-word interaction loop."""
    from listen import listen
    from voice import speak
    from wakeword import wait_for_wake_word

    print("JARVIS voice mode is ready. Say 'Hey Jarvis' to begin.")
    while True:
        try:
            wait_for_wake_word()
            speak("I'm listening.")
            spoken = listen()
            if not spoken:
                speak("I didn't catch that. Please try again.")
                continue

            response, should_exit = process_command(spoken)
            speak(response)
            if should_exit:
                break
            time.sleep(0.2)
        except KeyboardInterrupt:
            print("\nVoice mode stopped.")
            break
        except Exception as error:
            print(f"Voice mode error: {error}")
            time.sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="JARVIS desktop voice assistant")
    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Check setup dependencies and print a read-only report",
    )
    parser.add_argument(
        "--voice",
        action="store_true",
        help="Start hands-free wake-word mode instead of the desktop interface",
    )
    args = parser.parse_args()

    if args.diagnostics:
        from diagnostics import format_report
        print(format_report())
        return

    if args.voice:
        run_voice_mode()
    else:
        from ui import launch

        launch()


if __name__ == "__main__":
    main()
