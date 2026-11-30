"""Built-in desktop, web, and screen commands for JARVIS."""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser

import psutil

from process_cpu import get_top_cpu_processes
from ollama_storage import get_ollama_model_storage
from audio_devices import get_audio_device_status

from aliases import resolve_alias

from screen import capture_screen
from system_monitor import get_system_snapshot
from network_status import get_network_status
from startup_inventory import get_startup_apps
from vision import analyze_image


# --------------------------------------------------
# Websites
# --------------------------------------------------

WEBSITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
}


# --------------------------------------------------
# Windows Applications
# --------------------------------------------------

APPLICATIONS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "command prompt": "cmd.exe",
    "file explorer": "explorer.exe",
}


# --------------------------------------------------
# Application Launcher
# --------------------------------------------------

def _open_application(application: str) -> None:
    """Launch a Windows application."""

    subprocess.Popen(
        [application],
        shell=False,
    )


# --------------------------------------------------
# Web Search
# --------------------------------------------------

def _search(
    command: str,
    prefix: str,
    template: str,
    service: str,
) -> str | None:
    """Search a web service."""

    prefix_phrase = prefix.rstrip()
    if command != prefix_phrase and not command.startswith(prefix):
        return None

    query = command[len(prefix):].strip() if command.startswith(prefix) else ""

    if not query:
        return (
            f"Please tell me what you would like "
            f"to search for on {service}."
        )

    encoded_query = urllib.parse.quote_plus(query)

    webbrowser.open(
        template.format(query=encoded_query)
    )

    return f"Searching {service} for {query}."


# --------------------------------------------------
# System Information
# --------------------------------------------------

def _system_info() -> str:
    """Return basic computer information."""

    system = platform.system()
    version = platform.version()
    machine = platform.machine()

    return (
        f"You are running {system}. "
        f"System version: {version}. "
        f"Architecture: {machine}."
    )


# --------------------------------------------------
# Battery Information
# --------------------------------------------------

def _battery_status() -> str:
    """Return the current battery status."""

    battery = psutil.sensors_battery()

    if battery is None:
        return "I cannot detect a battery on this computer."

    percentage = round(battery.percent)

    if battery.power_plugged:
        status = "and the charger is connected."
    else:
        status = "and the charger is not connected."

    return (
        f"Your battery is at {percentage} percent "
        f"{status}"
    )


# --------------------------------------------------
# Uptime
# --------------------------------------------------

def _uptime_status() -> str:
    """Return how long the computer has been running."""

    elapsed = max(0, int(time.time() - psutil.boot_time()))
    days, remainder = divmod(elapsed, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60

    parts = []
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    if hours:
        parts.append(f"{hours} hour" + ("s" if hours != 1 else ""))
    if minutes or not parts:
        parts.append(f"{minutes} minute" + ("s" if minutes != 1 else ""))

    return "Your computer has been running for " + ", ".join(parts) + "."


def _top_processes(limit: int = 3) -> str:
    """Report the processes currently using the most memory."""
    processes = []
    for process in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = process.info
            memory_info = info.get("memory_info")
            if not memory_info:
                continue
            memory_mb = memory_info.rss / (1024 ** 2)
            processes.append((memory_mb, info.get("name") or "Unknown", info.get("pid")))
        except (psutil.Error, OSError, AttributeError, TypeError):
            continue
    if not processes:
        return "I could not read process information on this computer."
    processes.sort(key=lambda item: item[0], reverse=True)
    lines = [f"{name} (PID {pid}): {memory_mb:.0f} MB" for memory_mb, name, pid in processes[:limit]]
    return "Top memory-using processes: " + "; ".join(lines) + "."


def _ollama_status() -> str:
    """Check local Ollama service and report installed models."""
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/tags",
        headers={"Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            return "Ollama returned an unexpected status response."
    except (OSError, ValueError, TimeoutError):
        return "Ollama is not responding on this computer. Start Ollama and try again."
    models = payload.get("models", [])
    model_names = [
        str(item.get("name", "")).strip()
        for item in models if isinstance(item, dict) and item.get("name")
    ]
    configured = os.getenv("JARVIS_MODEL", "llama3").strip()
    installed = any(name == configured or name.startswith(configured + ":") for name in model_names)
    if not model_names:
        return "Ollama is running, but no local models are installed."
    shown = ", ".join(model_names[:5])
    if len(model_names) > 5:
        shown += f", and {len(model_names) - 5} more"
    status = f"Configured model '{configured}' is installed." if installed else f"Configured model '{configured}' was not found in the local model list."
    return f"Ollama is running. Installed models: {shown}. {status}"


# --------------------------------------------------
# System Health
# --------------------------------------------------

def _system_health() -> str:
    """Summarize local CPU, memory, and battery readings."""
    snapshot = get_system_snapshot()
    response = (
        f"System health: CPU usage {snapshot['cpu_percent']} percent; "
        f"memory {snapshot['memory_percent']} percent "
        f"({snapshot['memory_used_gb']} GB used)."
    )
    battery_percent = snapshot.get("battery_percent")
    if battery_percent is not None:
        state = "charging" if snapshot.get("battery_plugged") else "not charging"
        response += f" Battery {battery_percent} percent, {state}."
    return response


# --------------------------------------------------
# Screen Analysis
# --------------------------------------------------

def _analyze_screen() -> str:
    """Capture and analyze the current screen."""

    try:
        screenshot = capture_screen()

        return analyze_image(
            screenshot,
            "Describe what is currently visible on this "
            "computer screen. Identify the main application "
            "or window and summarize the important visible "
            "information. Keep the answer concise.",
        )

    except Exception as error:
        print(f"Screen analysis error: {error}")

        return "I was unable to analyze the screen."


# --------------------------------------------------
# Main Command Processor
# --------------------------------------------------

def _command_help() -> str:
    """Return a concise, accurate list of supported built-in commands."""
    return (
        "Here are some things I can do: open YouTube, Google, or GitHub; "
        "open Notepad, Calculator, Paint, Command Prompt, or File Explorer; "
        "search Google or YouTube for a topic; tell you the time, date, "
        "system information, or battery status; and analyze what is on your screen. "
        "Try: 'search Google for Python tutorials'."
    )


def execute(command: str, _resolve_alias: bool = True) -> str | None:
    """Execute a recognized JARVIS command."""

    normalized = command.casefold().strip()

    if normalized in {"export conversation", "export conversation history", "backup conversation history"}:
        from conversation import export_history

        try:
            export_path = export_history()
            return f"Conversation history exported locally to {export_path}."
        except OSError:
            return "I could not export conversation history. Check that the JARVIS data folder is writable."

    alias_target = resolve_alias(normalized) if _resolve_alias else None
    if alias_target:
        return execute(alias_target, _resolve_alias=False)

    if normalized in {"help", "commands", "list commands", "what can you do", "what can jarvis do"}:
        return _command_help()

    # --------------------------------------------------
    # Open Websites
    # --------------------------------------------------

    for name, url in WEBSITES.items():

        if normalized in {
            f"open {name}",
            f"launch {name}",
            f"go to {name}",
        }:

            webbrowser.open(url)

            return f"Opening {name.title()}."


    # --------------------------------------------------
    # Open Applications
    # --------------------------------------------------

    for name, application in APPLICATIONS.items():

        if normalized in {
            f"open {name}",
            f"launch {name}",
            f"start {name}",
        }:

            _open_application(application)

            return f"Opening {name.title()}."


    # --------------------------------------------------
    # Startup application inventory (read-only)
    # --------------------------------------------------

    if normalized in {
        "startup apps",
        "startup applications",
        "what apps start with windows",
        "which apps start with windows",
        "show startup apps",
    }:
        return get_startup_apps()


    # --------------------------------------------------
    # Time
    # --------------------------------------------------

    if normalized in {
        "time",
        "what time is it",
        "tell me the time",
        "current time",
    }:

        current_time = dt.datetime.now().astimezone()

        return current_time.strftime(
            "It is %I:%M %p."
        )


    # --------------------------------------------------
    # Date
    # --------------------------------------------------

    if normalized in {
        "date",
        "what is the date",
        "what's the date",
        "today's date",
    }:

        today = dt.datetime.now().astimezone()

        return today.strftime(
            "Today is %A, %B %d, %Y."
        )


    # --------------------------------------------------
    # System Information
    # --------------------------------------------------

    if normalized in {
        "system information",
        "system info",
        "computer information",
        "computer info",
        "what computer am i using",
    }:

        return _system_info()


    # --------------------------------------------------
    # Battery
    # --------------------------------------------------

    if normalized in {
        "battery",
        "battery status",
        "battery level",
        "what is my battery level",
        "what's my battery level",
        "how much battery do i have",
        "how much battery is left",
    }:

        return _battery_status()


    # --------------------------------------------------
    # Disk Space
    # --------------------------------------------------

    if normalized in {
        "disk space",
        "storage status",
        "storage information",
        "disk information",
        "how much storage do i have",
        "how much disk space is left",
    }:
        try:
            usage = shutil.disk_usage(".")
            total_gb = usage.total / (1024 ** 3)
            used_gb = (usage.total - usage.free) / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)
            percent = round((usage.total - usage.free) / usage.total * 100) if usage.total else 0
            return (
                f"Disk usage: {percent} percent. "
                f"{used_gb:.1f} GB used of {total_gb:.1f} GB; "
                f"{free_gb:.1f} GB free on the current drive."
            )
        except (OSError, ValueError):
            return "I could not read disk space information."


    # --------------------------------------------------
    # Uptime
    # --------------------------------------------------

    if normalized in {
        "uptime",
        "system uptime",
        "computer uptime",
        "how long has my computer been running",
    }:

        return _uptime_status()


    # --------------------------------------------------
    # Top CPU Processes (read-only)
    # --------------------------------------------------

    if normalized in {
        "top cpu processes",
        "cpu processes",
        "which apps use the most cpu",
        "process cpu status",
    }:
        return get_top_cpu_processes()


        # --------------------------------------------------
    # Top Memory Processes
    # --------------------------------------------------

    if normalized in {
        "top processes",
        "process status",
        "most memory usage",
        "memory hogs",
        "which apps use the most memory",
    }:
        return _top_processes()


    # --------------------------------------------------
    # Ollama Status
    # --------------------------------------------------

    if normalized in {"ollama status", "local ai status", "ai service status", "check ollama"}:
        return _ollama_status()


# --------------------------------------------------
    # System Health
    # --------------------------------------------------

    # Audio device inventory, read-only
    if normalized in {"audio devices", "audio device status", "microphone status", "speaker status", "check audio devices"}:
        return get_audio_device_status()


    # Local Ollama model storage report
    if normalized in {"ollama model storage", "ollama storage", "local model storage", "how much space do my ollama models use"}:
        return get_ollama_model_storage()


    if normalized in {"system health", "system status", "computer health", "computer status"}:
        return _system_health()


    # --------------------------------------------------
    # Screen Analysis
    # --------------------------------------------------

    if normalized in {
        "what is on my screen",
        "what's on my screen",
        "what is on the screen",
        "what's on the screen",
        "look at my screen",
        "describe my screen",
        "analyze my screen",
    }:

        return _analyze_screen()


    # --------------------------------------------------
    # Local Network Status (read-only; no internet probe)
    # --------------------------------------------------

    if normalized in {
        "network status",
        "network information",
        "network info",
        "show network status",
        "what is my network status",
        "what's my network status",
    }:
        return get_network_status()


    # --------------------------------------------------
    # Google Search
    # --------------------------------------------------

    result = _search(
        normalized,
        "search google for ",
        "https://www.google.com/search?q={query}",
        "Google",
    )

    if result:
        return result


    # --------------------------------------------------
    # YouTube Search
    # --------------------------------------------------

    result = _search(
        normalized,
        "search youtube for ",
        "https://www.youtube.com/results?search_query={query}",
        "YouTube",
    )

    if result:
        return result


    # --------------------------------------------------
    # No Command Matched
    # --------------------------------------------------

    return None