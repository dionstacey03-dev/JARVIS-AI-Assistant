"""Optional local OCR helpers; no image data is uploaded."""
from __future__ import annotations
from pathlib import Path
from screen import capture_screen, delete_capture


def extract_text(image_path: str, *, user_approved: bool = False) -> str:
    if not user_approved:
        raise PermissionError("Explicit approval is required before OCR.")
    path = Path(image_path).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        raise ValueError("Provide an existing supported image file.")
    if path.stat().st_size > 15 * 1024 * 1024:
        raise ValueError("Image exceeds the 15 MB OCR limit.")
    try:
        from PIL import Image
        import pytesseract
    except ImportError as error:
        raise RuntimeError("Install requirements-vision.txt and the Tesseract OCR engine.") from error
    with Image.open(path) as image:
        return pytesseract.image_to_string(image).strip()


def capture_and_ocr_screen(*, user_approved: bool = False) -> str:
    if not user_approved:
        raise PermissionError("Explicit approval is required before screen OCR.")
    path = capture_screen(user_approved=True)
    try:
        return extract_text(path, user_approved=True)
    finally:
        delete_capture(path)
