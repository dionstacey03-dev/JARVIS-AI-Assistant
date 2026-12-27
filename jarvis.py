"""Application entry point and command orchestration for JARVIS."""

from __future__ import annotations

import argparse
import time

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


def process_command(command: str) -> tuple[str, bool]:
    """Process one user request and return (response, should_exit)."""
    text = (command or "").strip()
    if not text:
        return "Please enter a request.", False

    normalized = text.casefold()
    if normalized in EXIT_COMMANDS:
        return "Goodbye. JARVIS is shutting down.", True

    try:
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
