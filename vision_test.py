"""Manual, consent-gated local screen vision smoke test."""
from vision import capture_and_analyze_screen

if __name__ == "__main__":
    approved = input("Capture and analyze your current screen locally? Type YES to approve: ").strip()
    if approved == "YES":
        print(capture_and_analyze_screen(
            "Describe the visible application and important on-screen information.",
            user_approved=True,
        ))
    else:
        print("Screen analysis cancelled.")
