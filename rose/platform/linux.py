"""Linux: PipeWire (wpctl, pw-play), MPRIS media players (playerctl), bash, Piper voice."""
from __future__ import annotations

import subprocess

SINK = "@DEFAULT_AUDIO_SINK@"
_PLAYER = {"playpause": "play-pause", "next": "next", "previous": "previous"}


def media_argv(action: str, percent: int) -> list[str]:
    if action in _PLAYER:
        return ["playerctl", _PLAYER[action]]
    if action == "mute":
        return ["wpctl", "set-mute", SINK, "toggle"]
    sign = "+" if action == "volume_up" else "-"
    return ["wpctl", "set-volume", "-l", "1.0", SINK, f"{percent}%{sign}"]


def media(action: str, percent: int) -> str | None:
    """Return None on success, else a short sentence saying what went wrong."""
    argv = media_argv(action, percent)
    try:
        cp = subprocess.run(argv, capture_output=True, text=True, timeout=5)
    except FileNotFoundError:
        return f"{argv[0]} isn't installed."
    except subprocess.TimeoutExpired:
        return f"{argv[0]} didn't respond."
    if cp.returncode == 0:
        return None
    if argv[0] == "playerctl":
        return "Nothing is playing that I can control."
    return "I couldn't change the volume."


def shell_argv(shell: str, command: str, cfg: dict) -> list[str]:
    return ["bash", "-lc", command]


def agent_argv(command: str, cfg: dict) -> list[str]:
    return ["bash", "-lc", command]


def agent_dir(project: str) -> str:
    return project
