"""Speech-to-text with faster-whisper (CPU, int8)."""
from __future__ import annotations

import numpy as np


class STT:
    def __init__(self, model: str = "base.en", language: str | None = "en", compute: str = "int8"):
        self.model_name, self.language, self.compute = model, language, compute
        self._model = None

    def load(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(self.model_name, device="cpu", compute_type=self.compute)
        return self._model

    def transcribe(self, pcm16: np.ndarray) -> str:
        audio = pcm16.astype(np.float32) / 32768.0
        segs, _ = self.load().transcribe(
            audio, language=self.language, beam_size=1, vad_filter=False,
            condition_on_previous_text=False, temperature=0.0,
        )
        return " ".join(s.text.strip() for s in segs).strip()
