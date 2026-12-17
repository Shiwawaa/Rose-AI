"""Rose's own music player: one mpv process at a time, so a new song replaces the old one.
Controlled through mpv's JSON socket. Linux only for now."""
from __future__ import annotations

import atexit
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .platform import IS_WIN

DUCKED = 25  # volume (%) while Rose is talking


class Player:
    def __init__(self, extra: tuple[str, ...] = ()):
        self.extra = extra
        self._proc: subprocess.Popen | None = None
        self._socket = ""
        self._volume = None  # volume to restore after ducking
        self._lock = threading.RLock()

    def available(self) -> bool:
        return not IS_WIN and bool(shutil.which("mpv"))

    @property
    def playing(self) -> bool:
        return bool(self._proc and self._proc.poll() is None)

    def play(self, url: str) -> bool:
        """Replace whatever is playing. False if mpv could not start."""
        with self._lock:
            self.stop()
            if not self._socket:  # private folder: nobody else can drive the player
                folder = tempfile.mkdtemp(prefix="rose-", dir=os.environ.get("XDG_RUNTIME_DIR"))
                self._socket = os.path.join(folder, "mpv.sock")
            argv = ["mpv", "--no-terminal", "--force-window=yes", f"--input-ipc-server={self._socket}",
                    "--ytdl-format=bestvideo[height<=?720]+bestaudio/best"]
            ytdl = Path(sys.executable).parent / "yt-dlp"  # the venv's copy, which pip can update
            if ytdl.exists():
                argv.append(f"--script-opts=ytdl_hook-ytdl_path={ytdl}")
            try:
                self._proc = subprocess.Popen(argv + [*self.extra, "--", url],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                return False
            end = time.monotonic() + 2
            while time.monotonic() < end:
                if self._proc.poll() is not None:
                    return False
                time.sleep(0.1)
            return True

    def stop(self) -> None:
        with self._lock:
            p, self._proc, self._volume = self._proc, None, None
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(3)
                except subprocess.TimeoutExpired:
                    p.kill()

    def command(self, *args):
        """Send one mpv command; return the reply dict, or None if the player isn't there."""
        if not self.playing:
            return None
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(2)
                s.connect(self._socket)
                s.sendall((json.dumps({"command": list(args)}) + "\n").encode())
                for line in s.makefile():
                    reply = json.loads(line)
                    if "error" in reply:  # anything else is an unrelated event
                        return reply
        except (OSError, ValueError):
            return None
        return None

    def duck(self) -> None:
        reply = self.command("get_property", "volume")
        if reply and reply.get("data") is not None:
            self._volume = reply["data"]
            self.command("set_property", "volume", min(DUCKED, self._volume))

    def unduck(self) -> None:
        if self._volume is not None:
            self.command("set_property", "volume", self._volume)
            self._volume = None


player = Player()
atexit.register(player.stop)
