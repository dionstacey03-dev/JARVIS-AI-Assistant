"""Local-only vision capabilities for JARVIS using Ollama."""
from __future__ import annotations
import os
from pathlib import Path
from urllib.parse import urlparse
from screen import capture_screen, delete_capture

VISION_MODEL = os.getenv("JARVIS_VISION_MODEL", "llava")
_MAX_IMAGE_BYTES = 15 * 1024 * 1024
_ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _ollama_chat(**kwargs):
    from ollama import chat
    return chat(**kwargs)


def _require_local_ollama() -> None:
    host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
    parsed = urlparse(host if "://" in host else f"http://{host}")
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise PermissionError("Screen/image analysis is restricted to a local Ollama server.")


def _validate_image(image_path: str) -> Path:
    path = Path(image_path).expanduser().resolve()
    if path.suffix.lower() not in _ALLOWED_SUFFIXES or not path.is_file():
        raise ValueError("Provide an existing supported image file.")
    if path.stat().st_size > _MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the 15 MB local analysis limit.")
    return path


def analyze_image(image_path: str, question: str, *, user_approved: bool = False) -> str:
    """Analyze a local image only after explicit consent and with a local Ollama endpoint."""
    if not user_approved:
        raise PermissionError("Explicit approval is required before image analysis.")
    path = _validate_image(image_path)
    if not isinstance(question, str) or not question.strip():
        raise ValueError("A question is required for image analysis.")
    _require_local_ollama()
    try:
        response = _ollama_chat(model=VISION_MODEL, messages=[{
            "role": "user", "content": question.strip(), "images": [str(path)],
        }])
        answer = response["message"]["content"].strip()
        return answer or "I couldn't determine what is in the image."
    except Exception:
        return f"I couldn't analyze the image. Please make sure the local {VISION_MODEL} model is installed and Ollama is running."


def capture_and_analyze_screen(question: str, *, user_approved: bool = False) -> str:
    """Capture, analyze locally, and always remove the temporary screenshot."""
    if not user_approved:
        raise PermissionError("Explicit approval is required before screen analysis.")
    path = capture_screen(user_approved=True)
    try:
        return analyze_image(path, question, user_approved=True)
    finally:
        delete_capture(path)
