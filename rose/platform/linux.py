"""Linux: PipeWire (wpctl, pw-play), MPRIS media players (playerctl), bash, Piper voice."""
from __future__ import annotations

import configparser
import os
import re
import shutil
import subprocess
from pathlib import Path

from ..apps import App
from ..permissions import is_destructive

SINK = "@DEFAULT_AUDIO_SINK@"
_PLAYER = {"playpause": "play-pause", "next": "next", "previous": "previous", "stop": "pause"}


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


# ── installed apps (desktop entries) ───────────────────────────
_POWER = re.compile(r"\b(reboot|poweroff|halt|logout|logoff|suspend|hibernate|loginctl)\b|dispatch\s+exit", re.I)


def app_dirs() -> list[Path]:
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    system = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    extra = [home / "flatpak/exports/share", "/var/lib/flatpak/exports/share"]
    dirs = [Path(d) / "applications" for d in [home, *system, *extra] if str(d)]
    return dirs + [Path("/var/lib/snapd/desktop/applications")]


def installed_apps() -> list[App]:
    """Visible menu entries only. Read every time, so new installs work at once."""
    found: dict[str, App | None] = {}
    for folder in app_dirs():
        for f in sorted(folder.rglob("*.desktop")):
            ident = "-".join(f.relative_to(folder).parts)[:-len(".desktop")]
            if ident not in found:          # earlier folders (the user's) win, even to hide
                found[ident] = _read_entry(f, ident)
    return [a for a in found.values() if a]


def _read_entry(path: Path, ident: str) -> App | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        e = parser["Desktop Entry"]
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return None
    command = e.get("Exec", "")
    if (e.get("Type") != "Application" or e.get("NoDisplay") == "true" or e.get("Hidden") == "true"
            or not e.get("Name") or (e.get("TryExec") and not shutil.which(e["TryExec"]))
            or is_destructive(command) or _POWER.search(command)):
        return None
    return App(e["Name"], str(path), ident, e.get("GenericName", ""),
               tuple(c for c in e.get("Categories", "").split(";") if c))


def default_browser() -> str:
    try:
        cp = subprocess.run(["xdg-settings", "get", "default-web-browser"],
                            capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return cp.stdout.strip().removesuffix(".desktop")


def launch(app: App, uri: str | None = None) -> None:
    subprocess.Popen(["gio", "launch", app.target] + ([uri] if uri else []),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
