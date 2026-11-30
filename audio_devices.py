"""Read-only audio device inventory for desktop diagnostics."""
from __future__ import annotations


def get_audio_device_status(pyaudio_module=None) -> str:
    """List input/output device names without opening audio streams."""
    if pyaudio_module is None:
        try:
            import pyaudio as pyaudio_module
        except ImportError:
            return "Audio device checks require PyAudio. Install the project requirements first."
    audio = None
    try:
        audio = pyaudio_module.PyAudio()
        inputs = []
        outputs = []
        for index in range(audio.get_device_count()):
            try:
                device = audio.get_device_info_by_index(index)
            except Exception:
                continue
            name = str(device.get("name") or f"Audio device {index}").strip()
            if device.get("maxInputChannels", 0) > 0:
                inputs.append(name)
            if device.get("maxOutputChannels", 0) > 0:
                outputs.append(name)
        if not inputs and not outputs:
            return "No audio input or output devices were detected."
        def summarize(label, names):
            if not names:
                return f"No {label} devices detected"
            shown = ", ".join(names[:4])
            if len(names) > 4:
                shown += f", and {len(names) - 4} more"
            return f"{label}: {shown}"
        return summarize("Microphones", inputs) + ". " + summarize("Speakers/output devices", outputs) + "."
    except Exception:
        return "I could not enumerate audio devices. Check your Windows audio drivers."
    finally:
        if audio is not None:
            try:
                audio.terminate()
            except Exception:
                pass
