"""Microphone capture and speech recognition for JARVIS."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

import speech_recognition as sr


recognizer = sr.Recognizer()
recognizer.energy_threshold = 250
recognizer.dynamic_energy_threshold = True
recognizer.pause_threshold = 0.8

_VOSK_MODEL: Any = None
_VOSK_MODEL_PATH: str | None = None
_VOSK_MODEL_LOCK = threading.Lock()


class AudioCancelledError(Exception):
    """Raised when a voice request is cancelled before recognition."""


def configured_device_index() -> int | None:
    """Return the optional microphone index configured in the environment."""
    raw = os.getenv("JARVIS_MIC_DEVICE_INDEX", "").strip()
    if not raw:
        return None
    try:
        index = int(raw)
    except ValueError as error:
        raise ValueError("JARVIS_MIC_DEVICE_INDEX must be a whole number.") from error
    if index < 0:
        raise ValueError("JARVIS_MIC_DEVICE_INDEX must be zero or greater.")
    return index


def configured_stt_provider() -> str:
    """Return the selected speech-recognition provider."""
    provider = os.getenv("JARVIS_STT_PROVIDER", "google").strip().lower()
    if provider not in {"google", "vosk"}:
        raise ValueError("JARVIS_STT_PROVIDER must be 'google' or 'vosk'.")
    return provider


def configured_vosk_model_path() -> str | None:
    """Return a configured local Vosk model directory, if any."""
    raw = os.getenv("JARVIS_VOSK_MODEL_PATH", "").strip()
    return raw or None


def _load_vosk_model(model_path: str) -> Any:
    """Load and cache a Vosk model. Vosk is an optional dependency."""
    global _VOSK_MODEL, _VOSK_MODEL_PATH
    path = str(Path(model_path).expanduser().resolve())
    if not Path(path).is_dir():
        raise FileNotFoundError(
            f"Vosk model directory not found: {path}. Set JARVIS_VOSK_MODEL_PATH "
            "to an extracted Vosk model folder."
        )

    with _VOSK_MODEL_LOCK:
        if _VOSK_MODEL is None or _VOSK_MODEL_PATH != path:
            try:
                from vosk import Model
            except ImportError as error:
                raise RuntimeError(
                    "Offline recognition requires the optional 'vosk' package. "
                    "Install requirements-voice-offline.txt."
                ) from error
            _VOSK_MODEL = Model(path)
            _VOSK_MODEL_PATH = path
    return _VOSK_MODEL


def recognize_vosk(audio: sr.AudioData, model_path: str | None = None) -> str:
    """Transcribe an audio phrase locally with Vosk; no network call is made."""
    selected_path = model_path or configured_vosk_model_path()
    if not selected_path:
        raise RuntimeError(
            "Vosk model path is not configured. Set JARVIS_VOSK_MODEL_PATH "
            "to the extracted local model directory."
        )
    try:
        from vosk import KaldiRecognizer
    except ImportError as error:
        raise RuntimeError(
            "Offline recognition requires the optional 'vosk' package. "
            "Install requirements-voice-offline.txt."
        ) from error

    model = _load_vosk_model(selected_path)
    pcm_data = audio.get_raw_data(convert_rate=16000, convert_width=2)
    decoder = KaldiRecognizer(model, 16000)
    decoder.AcceptWaveform(pcm_data)
    result = json.loads(decoder.FinalResult())
    return str(result.get("text", "")).strip()


def list_microphones() -> list[str]:
    """Return available microphone names without opening a recording stream."""
    return sr.Microphone.list_microphone_names()


def audio_diagnostics() -> dict[str, object]:
    """Collect microphone configuration and speech-provider readiness."""
    devices = list_microphones()
    selected = configured_device_index()
    provider = configured_stt_provider()
    model_path = configured_vosk_model_path()
    model_ready = bool(model_path and Path(model_path).expanduser().is_dir())
    return {
        "microphones": devices,
        "selected_index": selected,
        "selected_name": devices[selected] if selected is not None and selected < len(devices) else None,
        "configured_voice": os.getenv("JARVIS_VOICE", "en-US-GuyNeural"),
        "recognition": "Vosk (offline/local)" if provider == "vosk" else "Google Speech Recognition (online)",
        "stt_provider": provider,
        "vosk_model_path": model_path,
        "vosk_model_ready": model_ready,
        "tts": "Microsoft Edge TTS (online)",
    }


def listen(
    timeout: float = 10,
    phrase_time_limit: float = 10,
    device_index: int | None = None,
    cancel_event: threading.Event | None = None,
) -> str | None:
    """Listen for one phrase and return recognized text.

    Capture is bounded by timeout and phrase_time_limit. A cancellation event
    can prevent capture or discard its result; active capture ends at the
    configured phrase time limit.
    """
    if cancel_event and cancel_event.is_set():
        raise AudioCancelledError("Voice capture was cancelled.")

    selected_device = device_index
    if selected_device is None:
        selected_device = configured_device_index()

    try:
        with sr.Microphone(device_index=selected_device) as source:
            print("Listening...")
            audio = recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=phrase_time_limit,
            )

        if cancel_event and cancel_event.is_set():
            raise AudioCancelledError("Voice capture was cancelled.")

        provider = configured_stt_provider()
        print(f"Recognizing with {provider}...")
        if provider == "vosk":
            text = recognize_vosk(audio)
        else:
            text = recognizer.recognize_google(audio)

        print(f"You: {text}")
        return text.strip().lower() or None

    except AudioCancelledError:
        raise
    except sr.WaitTimeoutError:
        print("No speech detected before the listening timeout.")
        return None
    except sr.UnknownValueError:
        print("I couldn't understand the audio.")
        return None
    except sr.RequestError as error:
        print(f"Speech recognition service error: {error}")
        return None
    except (OSError, AttributeError, ValueError, RuntimeError, FileNotFoundError) as error:
        print(f"Speech recognition error: {error}")
        return None
