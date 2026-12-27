"""Manual, consent-gated screen capture smoke test."""
from screen import capture_screen, delete_capture

if __name__ == "__main__":
    approved = input("Capture your current screen once? Type YES to approve: ").strip()
    if approved == "YES":
        path = capture_screen(user_approved=True)
        try:
            print("Temporary screenshot captured:", path)
        finally:
            delete_capture(path)
    else:
        print("Screen capture cancelled.")
