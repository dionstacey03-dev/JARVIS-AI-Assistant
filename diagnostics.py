"""Read-only setup diagnostics for JARVIS."""
from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnostic:
    name: str
    status: str
    detail: str


MODULE_CHECKS = (
    ("SpeechRecognition", "speech_recognition"),
    ("PyAudio", "pyaudio"),
    ("psutil", "psutil"),
    ("Pillow", "PIL"),
    ("edge-tts", "edge_tts"),
    ("pygame", "pygame"),
    ("Ollama Python client", "ollama"),
    ("Tkinter", "tkinter"),
)


def run_diagnostics() -> list[Diagnostic]:
    """Check runtime and dependency availability without launching services."""
    results = [
        Diagnostic("Python", "OK" if sys.version_info >= (3, 10) else "FAIL", platform.python_version()),
        Diagnostic("Operating system", "OK" if platform.system() == "Windows" else "WARN",
                   f"{platform.system()} (JARVIS desktop is designed for Windows)"),
    ]
    for display_name, module_name in MODULE_CHECKS:
        try:
            available = importlib.util.find_spec(module_name) is not None
        except (ImportError, ValueError):
            available = False
        results.append(Diagnostic(display_name, "OK" if available else "FAIL",
                                 "module found" if available else "module not found"))
    ollama_path = shutil.which("ollama")
    results.append(Diagnostic("Ollama CLI", "OK" if ollama_path else "WARN",
                              ollama_path or "not found on PATH; local AI features may be unavailable"))
    return results


def format_report(results: list[Diagnostic] | None = None) -> str:
    """Format diagnostics for terminal output."""
    results = results if results is not None else run_diagnostics()
    lines = ["JARVIS Setup Diagnostics", "=" * 25]
    lines.extend(f"[{item.status}] {item.name}: {item.detail}" for item in results)
    lines.append("")
    lines.append("This checks software availability only; it does not test microphone, speaker, or model runtime.")
    if any(item.status == "FAIL" for item in results):
        lines.append("Action: install missing dependencies from requirements.txt in your active virtual environment.")
    elif any(item.status == "WARN" for item in results):
        lines.append("Review warnings above. Basic desktop commands may still work.")
    else:
        lines.append("All checked software dependencies appear available.")
    return "\n".join(lines)
