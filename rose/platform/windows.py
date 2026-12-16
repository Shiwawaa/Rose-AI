"""Windows: virtual media keys, PowerShell / cmd, coding agent inside WSL."""
from __future__ import annotations

import re

VK = {
    "playpause": 0xB3, "next": 0xB0, "previous": 0xB1,
    "mute": 0xAD, "volume_up": 0xAF, "volume_down": 0xAE,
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
