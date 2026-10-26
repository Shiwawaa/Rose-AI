"""Text-to-speech. 'sapi' = Windows built-in voices via PowerShell (zero install, stoppable);
'piper' = neural voice (better), played through winsound."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading

IS_WIN = sys.platform.startswith("win")

_SAPI_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$hint = $env:ROSE_VOICE
if ($hint) {
  foreach ($v in $s.GetInstalledVoices()) {
    if ($v.VoiceInfo.Name -like "*$hint*") { $s.SelectVoice($v.VoiceInfo.Name); break }
  }
}
$s.Rate = [int]$env:ROSE_RATE
$s.Speak($env:ROSE_TEXT)
"""


class TTS:
    def __init__(self, cfg: dict):
        self.v = cfg["voice"]
        self.backend = self.v["tts_backend"] if IS_WIN else "none"
        self.speaking = False
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def speak(self, text: str):
        text = (text or "").strip()
        if not text or self.backend == "none":
            return
        with self._lock:  # one voice at a time
            self.speaking = True
            try:
                if self.backend == "piper":
                    self._piper(text)
                else:
                    self._sapi(text)
            finally:
                self._proc = None
                self.speaking = False

    def stop(self):
        p = self._proc
        if p and p.poll() is None:
            p.kill()
        if self.backend == "piper" and IS_WIN:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)

    def _sapi(self, text: str):
        env = {**os.environ, "ROSE_TEXT": text, "ROSE_VOICE": self.v["tts_voice_hint"],
               "ROSE_RATE": str(self.v["tts_rate"])}
        self._proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI_SCRIPT],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._proc.wait()

    def _piper(self, text: str):
        import winsound
        out = os.path.join(tempfile.gettempdir(), "rose_tts.wav")
        self._proc = subprocess.Popen(
            [self.v["piper_exe"], "--model", self.v["piper_model"], "--output_file", out],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._proc.communicate(text.encode("utf-8"))
        if self._proc.returncode == 0:
            winsound.PlaySound(out, winsound.SND_FILENAME)  # blocks until done or purged
