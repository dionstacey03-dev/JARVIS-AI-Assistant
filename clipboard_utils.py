"""Clipboard helper used by the desktop response-copy action."""


def copy_text_to_clipboard(clipboard, text: str) -> bool:
    """Replace clipboard contents with text; return False for empty text."""
    if not text:
        return False
    clipboard.clipboard_clear()
    clipboard.clipboard_append(text)
    return True
