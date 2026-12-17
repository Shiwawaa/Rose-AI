"""Windows: virtual media keys, PowerShell / cmd, coding agent inside WSL."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from ..apps import App

VK = {
    "playpause": 0xB3, "next": 0xB0, "previous": 0xB1,
    "stop": 0xB2, "mute": 0xAD, "volume_up": 0xAF, "volume_down": 0xAE,
}


def press_key(vk: int, times: int = 1) -> None:
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


def media(action: str, percent: int) -> str | None:
    press_key(VK[action], max(1, percent // 2) if action.startswith("volume") else 1)  # one press ≈ 2%
    return None


def shell_argv(shell: str, command: str, cfg: dict) -> list[str]:
    if shell == "wsl":
        return ["wsl", "-d", cfg["system"]["wsl_distro"], "--", "bash", "-lc", command]
    if shell == "cmd":
        return ["cmd", "/c", command]
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]


def agent_argv(command: str, cfg: dict) -> list[str]:
    return shell_argv("wsl", command, cfg)


def agent_dir(project: str) -> str:
    """C:\\Users\\x → /mnt/c/Users/x"""
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", project)
    if not m:
        return project.replace("\\", "/")
    return f"/mnt/{m.group(1).lower()}/" + m.group(2).replace("\\", "/")


# ── installed apps (Start Menu shortcuts) ──────────────────────
# Windows' own tools mostly have no shortcut, so they are named here.
BUILTIN = [App("Notepad", "notepad"), App("Calculator", "calc", categories=("Calculator",)),
           App("File Explorer", "explorer", categories=("FileManager",)),
           App("Terminal", "wt", categories=("TerminalEmulator",)), App("Settings", "ms-settings:")]


def installed_apps() -> list[App]:
    apps = list(BUILTIN)
    for base in ("APPDATA", "PROGRAMDATA"):
        root = Path(os.environ.get(base, "")) / "Microsoft/Windows/Start Menu/Programs"
        if os.environ.get(base) and root.is_dir():
            apps += [App(f.stem, str(f), f.stem) for f in root.rglob("*.lnk")
                     if "uninstall" not in f.stem.lower()]
    return apps


def default_browser() -> str:
    return ""


def launch(app: App, uri: str | None = None) -> None:
    subprocess.Popen(["cmd", "/c", "start", "", app.target] + ([uri] if uri else []), shell=False)
