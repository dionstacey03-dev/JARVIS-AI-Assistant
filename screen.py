"""One-shot, explicitly approved local screen capture for JARVIS."""
from __future__ import annotations
import tempfile
from pathlib import Path
from PIL import ImageGrab

_CAPTURE_PREFIX = "jarvis-screen-"


def capture_screen(*, user_approved: bool = False) -> str:
    """Capture to a unique temporary PNG only after explicit per-capture approval."""
    if not user_approved:
        raise PermissionError("Explicit approval is required before capturing the screen.")
    print("JARVIS screen capture started; this is a one-time, local capture.")
    handle = tempfile.NamedTemporaryFile(prefix=_CAPTURE_PREFIX, suffix=".png", delete=False)
    path = Path(handle.name)
    handle.close()
    try:
        ImageGrab.grab().save(path)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return str(path)


def delete_capture(path: str | Path) -> bool:
    """Delete only JARVIS-created temporary captures, never arbitrary user files."""
    candidate = Path(path).resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    if candidate.parent != temp_root or not candidate.name.startswith(_CAPTURE_PREFIX):
        return False
    try:
        candidate.unlink()
        return True
    except FileNotFoundError:
        return False
