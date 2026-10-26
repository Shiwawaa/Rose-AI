"""Energy-based speech segmenter: feed mic frames, get back complete utterances."""
from __future__ import annotations

from collections import deque

import numpy as np


class Segmenter:
    def __init__(self, sample_rate: int = 16000, frame_ms: int = 32, min_rms: float = 350,
                 silence_ms: int = 700, min_speech_ms: int = 300, max_s: float = 14.0, preroll_ms: int = 320):
        self.sr = sample_rate
        self.frame_ms = frame_ms
        self.min_rms = min_rms
        self.floor = min_rms / 3.0          # adaptive noise floor
        self.silence_frames = max(1, silence_ms // frame_ms)
        self.min_speech_frames = max(1, min_speech_ms // frame_ms)
        self.max_frames = int(max_s * 1000 / frame_ms)
        self.preroll: deque = deque(maxlen=max(1, preroll_ms // frame_ms))
        self.reset()

    def reset(self):
        self.active = False
        self.buf: list[np.ndarray] = []
        self.quiet = 0
        self.speech_frames = 0
        self.hot = 0
        self.preroll.clear()

    @property
    def threshold(self) -> float:
        return max(self.min_rms, self.floor * 3.0)

    def feed(self, frame: np.ndarray) -> np.ndarray | None:
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        loud = rms > self.threshold
        if not self.active:
            if not loud:
                self.floor = 0.95 * self.floor + 0.05 * rms   # learn the room noise
                self.hot = 0
                self.preroll.append(frame)
                return None
            self.hot += 1
            self.preroll.append(frame)
            if self.hot >= 2:  # two loud frames in a row → speech started
                self.active = True
                self.buf = list(self.preroll)
                self.quiet = 0
                self.speech_frames = self.hot
            return None
        # active
        self.buf.append(frame)
        if loud:
            self.quiet = 0
            self.speech_frames += 1
        else:
            self.quiet += 1
        done = self.quiet >= self.silence_frames or len(self.buf) >= self.max_frames
        if not done:
            return None
        seg = np.concatenate(self.buf) if self.speech_frames >= self.min_speech_frames else None
        self.reset()
        return seg
