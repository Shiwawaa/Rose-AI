"""Always-on microphone loop: wake phrase → command → Rose answers out loud → short follow-up window."""
from __future__ import annotations

import queue
import sys
import threading
import time

import numpy as np

from ..player import player
from .segmenter import Segmenter
from .wake import extract_command, is_noise

SR = 16000
FRAME = 512  # 32 ms


def beep(freq: int = 880, ms: int = 90):
    if sys.platform.startswith("win"):
        import winsound
        winsound.Beep(freq, ms)


class Listener(threading.Thread):
    def __init__(self, cfg, state, assistant, stt, tts):
        super().__init__(daemon=True, name="listener")
        self.cfg, self.state, self.assistant, self.stt, self.tts = cfg, state, assistant, stt, tts
        self.v = cfg["voice"]
        self.q: queue.Queue = queue.Queue(maxsize=400)
        self.seg = Segmenter(SR, 32, min_rms=self.v["min_rms"])
        self.awake_until = 0.0
        self.asked = False  # True when you opened the window yourself
        self.stop_flag = threading.Event()

    # called from the tray ("Talk now")
    def open_window(self, seconds: float | None = None):
        self.asked = True
        self.awake_until = time.time() + (seconds or self.v["followup_s"])
        self.state.set_activity("listening")
        beep(1200, 70)

    def _audio_cb(self, indata, frames, t, status):
        try:
            self.q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def run(self):
        import sounddevice as sd
        print("[rose] loading speech model (first run downloads it)…", flush=True)
        self.stt.load()
        print(f"[rose] listening — say \"Hey Rose\"", flush=True)
        with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=FRAME,
                            device=self.v["mic_device"], callback=self._audio_cb):
            while not self.stop_flag.is_set():
                try:
                    frame = self.q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if self.state.muted or self.tts.speaking:
                    self.seg.reset()
                    self._drain()
                    continue
                utt = self.seg.feed(frame)
                if utt is not None:
                    try:
                        self._on_utterance(utt)
                    except Exception as e:
                        print(f"[rose] listener error: {e}", flush=True)
                    self._drain()
                    self.seg.reset()

    def _drain(self):
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass

    def _on_utterance(self, utt: np.ndarray):
        text = self.stt.transcribe(utt)
        if is_noise(text):
            return
        now = time.time()
        # while music plays, lyrics must not pass as follow-up commands
        in_window = now < self.awake_until and (self.asked or not player.playing)
        cmd = extract_command(text, self.v["wake_regex"])
        if cmd is None:
            if not in_window:
                return          # not for me
            cmd = text          # follow-up inside the conversation window
        if cmd == "":
            self.open_window()  # "Hey Rose" alone → listen for the next sentence
            return
        beep(1000, 50)
        self.asked = False
        self.state.set_activity("thinking")
        reply = self.assistant.handle(cmd, source="voice")
        spoken = reply["spoken"]
        if spoken:
            self.state.set_activity("speaking")
            self.tts.speak(spoken)
        self.awake_until = time.time() + self.v["followup_s"]
        self.state.set_activity("listening")
