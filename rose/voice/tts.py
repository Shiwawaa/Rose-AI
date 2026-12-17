"""Text-to-speech. 'piper' = neural voice (Linux and Windows);
'sapi' = Windows built-in voices via PowerShell (zero install, stoppable)."""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading

from ..platform import IS_WIN
from ..player import player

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
        self.backend = self.v["tts_backend"]
        if self.backend == "sapi" and not IS_WIN:
            self.backend = "none"
        self.speaking = False
        self._proc: subprocess.Popen | None = None
        self._stopped = False
        self._lock = threading.Lock()

    def speak(self, text: str):
        text = (text or "").strip()
        if not text or self.backend == "none":
            return
        with self._lock:  # one voice at a time
            self.speaking = True
            self._stopped = False
            player.duck()  # lower the song while Rose talks
            try:
                if self.backend == "piper":
                    self._piper(text)
                else:
                    self._sapi(text)
            except OSError as e:  # missing program: keep running, but say why it's silent
                print(f"[rose] speech failed: {e}", flush=True)
            finally:
                self._proc = None
                self.speaking = False
                player.unduck()

    def stop(self):
        self._stopped = True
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
        fd, out = tempfile.mkstemp(prefix="rose_tts_", suffix=".wav")
        os.close(fd)
        try:
            self._proc = subprocess.Popen(
                [self.v["piper_exe"], "--model", self.v["piper_model"], "--output_file", out],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _, err = self._proc.communicate(text.encode("utf-8"))
            if self._stopped:
                return
            if self._proc.returncode != 0:
                print(f"[rose] piper failed: {err.decode(errors='replace')[-300:]}", flush=True)
                return
            self._play(out)
        finally:
            os.unlink(out)

    def _play(self, path: str):  # blocks until done or stopped
        if IS_WIN:
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME)
        else:
            self._proc = subprocess.Popen(["pw-play", path])
            self._proc.wait()
