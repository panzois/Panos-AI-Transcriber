from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

LANGUAGE_NAMES = {
    "en": "English",
    "el": "Greek",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
}


def load_whisper_model(model_name: str):
    """Load a Whisper model once and reuse across chunks."""
    import whisper

    logger.info("Loading Whisper model: %s", model_name)
    return whisper.load_model(model_name)


def detect_spoken_language(model, audio_path: str) -> str:
    """Detect language once from the start of the audio file."""
    import torch
    from whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim

    dtype = torch.float32
    mel = log_mel_spectrogram(audio_path, model.dims.n_mels, padding=N_SAMPLES)
    mel_segment = pad_or_trim(mel, N_FRAMES).to(model.device).to(dtype)
    _, probs = model.detect_language(mel_segment)
    return max(probs, key=probs.get)


def language_label(code: str) -> str:
    return LANGUAGE_NAMES.get(code, code)


def transcribe(
    model,
    audio_path: str,
    language: str | None = None,
) -> dict[str, Any]:
    """Transcribe audio. Pass a language code to lock it for the whole job."""
    kwargs: dict[str, Any] = {
        "fp16": False,
        "verbose": False,
        "task": "transcribe",
    }
    if language:
        kwargs["language"] = language
    return model.transcribe(audio_path, **kwargs)


def extract_text(result: dict[str, Any]) -> str:
    return (result.get("text") or "").strip()


def extract_segments(result: dict[str, Any]) -> list[dict]:
    return list(result.get("segments") or [])
