"""Read-only sampling of local process CPU usage."""
from __future__ import annotations

import time

import psutil


def _sample_cpu_processes() -> list[tuple[str, float]]:
    """Sample process CPU usage over a short interval."""
    processes = []
    for process in psutil.process_iter(["name"]):
        try:
            process.cpu_percent(interval=None)
            processes.append(process)
        except (psutil.Error, OSError):
            continue
    time.sleep(0.25)
    results: list[tuple[str, float]] = []
    for process in processes:
        try:
            percent = process.cpu_percent(interval=None)
            name = process.info.get("name") or f"PID {process.pid}"
            results.append((str(name), float(percent)))
        except (psutil.Error, OSError):
            continue
    return results


def get_top_cpu_processes() -> str:
    """Return a concise top-three CPU process report."""
    try:
        samples = _sample_cpu_processes()
    except (psutil.Error, OSError):
        samples = []
    samples = sorted(samples, key=lambda item: item[1], reverse=True)
    if not samples:
        return "I could not read process CPU usage on this computer."
    top = [item for item in samples if item[1] > 0][:3]
    if not top:
        return "No process showed measurable CPU activity during the sample."
    lines = ["Top CPU-consuming processes (brief local sample):"]
    lines.extend(f"- {name}: {percent:.1f}%" for name, percent in top)
    lines.append("This is a read-only report; no processes were changed.")
    return "\n".join(lines)
