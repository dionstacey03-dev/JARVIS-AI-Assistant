"""Wake-word detection for JARVIS."""

import speech_recognition as sr

from listen import configured_device_index, configured_stt_provider, recognize_vosk


WAKE_PHRASES = (
    "hey jarvis",
    "okay jarvis",
    "ok jarvis",
)

recognizer = sr.Recognizer()

recognizer.energy_threshold = 250
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 0.8


def recognize_audio(audio: sr.AudioData) -> str:
    """Transcribe wake-word audio with the configured provider."""
    if configured_stt_provider() == "vosk":
        return recognize_vosk(audio).casefold()
    return recognizer.recognize_google(audio).casefold()


def wait_for_wake_word() -> None:
    """Wait until a supported wake phrase is recognized."""

    print("👂 Waiting for wake word...")

    with sr.Microphone(device_index=configured_device_index()) as source:

        # Calibrate microphone once
        recognizer.adjust_for_ambient_noise(
            source,
            duration=1
        )

        while True:
            try:
                audio = recognizer.listen(
                    source,
                    timeout=5,
                    phrase_time_limit=4
                )

                print("🧠 Checking...")

                heard = recognize_audio(audio)

                print(f"Heard: {heard}")

                if any(
                    phrase in heard
                    for phrase in WAKE_PHRASES
                ):
                    print("🤖 Wake word detected!")
                    return

            except sr.WaitTimeoutError:
                continue

            except sr.UnknownValueError:
                print("❓ Didn't understand.")
                continue

            except sr.RequestError as error:
                print("❌ Speech recognition service unavailable.")
                raise RuntimeError(
                    "Speech recognition service is unavailable."
                ) from error
