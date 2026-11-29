"""100% on-device offline speech-to-text for oral vivas (faster-whisper tiny.en int8)."""
from __future__ import annotations

import io
import math
import threading
import wave
from typing import Any

import numpy as np

_LOCK = threading.Lock()
_MODEL: Any = None
_LOAD_ERROR: str | None = None

_HALLUCINATIONS = {
    "thank you", "thank you.", "thanks for watching", "thanks for watching.",
    "you", "you.", "bye", "bye.", "[blank_audio]", "(blank audio)", "silence",
}


def is_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _get_model():
    global _MODEL, _LOAD_ERROR
    if _MODEL is not None:
        return _MODEL
    with _LOCK:
        if _MODEL is not None:
            return _MODEL
        try:
            from faster_whisper import WhisperModel
            try:
                _MODEL = WhisperModel("tiny.en", device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                _MODEL = WhisperModel("tiny.en", device="cpu", compute_type="int8")
            _LOAD_ERROR = None
            return _MODEL
        except Exception as exc:
            _LOAD_ERROR = str(exc)
            raise


def _decode_wav_pcm16(raw: bytes) -> tuple[np.ndarray, float] | None:
    if len(raw) < 44 or raw[:4] != b"RIFF":
        return None
    try:
        with wave.open(io.BytesIO(raw), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        if sw != 2 or not frames:
            return None
        pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            pcm = pcm.reshape(-1, ch).mean(axis=1)
        if sr != 16000 and len(pcm) > 0:
            target_len = max(1, int(round(len(pcm) * 16000.0 / sr)))
            x_old = np.linspace(0.0, 1.0, len(pcm), endpoint=False)
            x_new = np.linspace(0.0, 1.0, target_len, endpoint=False)
            pcm = np.interp(x_new, x_old, pcm).astype(np.float32)
        rms = float(math.sqrt(float(np.mean(pcm * pcm)))) if len(pcm) else 0.0
        return pcm, rms
    except Exception:
        return None


def transcribe_bytes(raw: bytes) -> dict[str, Any]:
    """Transcribe oral viva WAV/WebM audio completely on-device (zero cloud audio egress)."""
    if not raw or len(raw) < 100:
        return {"text": "", "offline": True, "engine": "faster-whisper"}

    decoded = _decode_wav_pcm16(raw)
    if decoded is not None:
        audio, rms = decoded
        if len(audio) < 2400 or rms < 0.003:
            return {"text": "", "offline": True, "engine": "faster-whisper"}
        source: Any = audio
        duration_s = len(audio) / 16000.0
    else:
        source = io.BytesIO(raw)
        rms = 1.0
        duration_s = 2.0

    model = _get_model()
    with _LOCK:
        segments, _info = model.transcribe(
            source,
            language="en",
            beam_size=1,
            best_of=1,
            vad_filter=duration_s >= 2.5,
            condition_on_previous_text=False,
            no_speech_threshold=0.65,
        )
        parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]

    text = " ".join(parts).strip()
    if text.lower() in _HALLUCINATIONS and rms < 0.015:
        text = ""
    return {"text": text, "offline": True, "engine": "faster-whisper"}


def status() -> dict[str, Any]:
    avail = is_available()
    return {
        "available": avail,
        "loaded": _MODEL is not None,
        "engine": "faster-whisper" if avail else "none",
        "model": "tiny.en",
        "offline": True,
        "error": _LOAD_ERROR,
    }
