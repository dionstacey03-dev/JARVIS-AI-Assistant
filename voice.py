"""Serialized online neural text-to-speech playback for JARVIS."""

from __future__ import annotations

import asyncio
import os
import queue
import tempfile
import threading
import uuid
from collections.abc import Callable

import edge_tts
import pygame


VOICE = os.getenv("JARVIS_VOICE", "en-US-GuyNeural")
_PLAYBACK_LOCK = threading.Lock()


async def _speak_async(text: str) -> None:
    """Synthesize and play one phrase, cleaning up its temporary audio file."""
    temp_path = os.path.join(
        tempfile.gettempdir(),
        f"jarvis-{uuid.uuid4().hex}.mp3",
    )
    try:
        await edge_tts.Communicate(text, VOICE).save(temp_path)

        # Keep mixer cleanup inside the same lock as playback. Otherwise one
        # caller's finally block could stop another caller's newly started audio.
        with _PLAYBACK_LOCK:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init()

                pygame.mixer.music.load(temp_path)
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy():
                    await asyncio.sleep(0.1)
            finally:
                if pygame.mixer.get_init():
                    try:
                        pygame.mixer.music.stop()
                        pygame.mixer.music.unload()
                    except pygame.error:
                        pass
    finally:
        try:
            os.remove(temp_path)
        except FileNotFoundError:
            pass

def _speak_sync(text: str) -> None:
    asyncio.run(_speak_async(text))


class SpeechQueue:
    """Single-worker speech queue that prevents overlapping TTS playback."""

    def __init__(self, speak_callable: Callable[[str], None] = _speak_sync) -> None:
        self._speak_callable = speak_callable
        self._items: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._closed = False

    def enqueue(self, text: str) -> bool:
        """Queue non-empty text; return False after shutdown."""
        phrase = str(text or "").strip()
        if not phrase:
            return True
        with self._lock:
            if self._closed:
                return False
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._run,
                    name="JARVIS-SpeechQueue",
                    daemon=True,
                )
                self._worker.start()
            self._items.put(phrase)
        return True

    def _run(self) -> None:
        while True:
            phrase = self._items.get()
            try:
                if phrase is None:
                    return
                try:
                    self._speak_callable(phrase)
                except Exception as error:
                    # TTS failure must not terminate the desktop command center.
                    print(f"Text-to-speech error: {error}")
            finally:
                self._items.task_done()

    def shutdown(self, wait: bool = False) -> None:
        """Stop accepting new speech and let queued phrases finish."""
        with self._lock:
            if self._closed:
                worker = self._worker
            else:
                self._closed = True
                worker = self._worker
                if worker and worker.is_alive():
                    self._items.put(None)
        if wait and worker and worker.is_alive():
            worker.join()


_speech_queue = SpeechQueue()


def enqueue_speech(text: str) -> bool:
    """Queue speech for background playback without blocking the caller."""
    if not text:
        return True
    print(f"JARVIS: {text}")
    return _speech_queue.enqueue(text)


def speak(text: str) -> None:
    """Speak synchronously; use enqueue_speech from UI/event-loop threads."""
    if not text:
        return
    print(f"JARVIS: {text}")
    try:
        _speak_sync(str(text))
    except Exception as error:
        print(f"Text-to-speech error: {error}")


def stop_speech() -> None:
    """Stop current playback; queued phrases remain available."""
    if pygame.mixer.get_init():
        try:
            pygame.mixer.music.stop()
        except pygame.error:
            pass


def shutdown_speech(wait: bool = False) -> None:
    """Shut down the background speech queue during application exit."""
    stop_speech()
    _speech_queue.shutdown(wait=wait)
