"""Media/volume control via Windows virtual media keys (no extra dependencies)."""
from __future__ import annotations

import sys
import urllib.parse
import webbrowser

from . import Ctx, Result, skill

VK = {
    "playpause": 0xB3, "next": 0xB0, "previous": 0xB1,
    "mute": 0xAD, "volume_up": 0xAF, "volume_down": 0xAE,
}


def press_key(vk: int, times: int = 1) -> None:
    if not sys.platform.startswith("win"):
        return  # no-op off Windows (tests)
    import ctypes
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


@skill("media_control", "Control whatever is playing and the system volume.", 0,
       {"action": "playpause | next | previous | mute | volume_up | volume_down", "steps": "volume steps (default 5)"})
def media_control(args, ctx: Ctx) -> Result:
    action = str(args.get("action", "")).lower()
    if action not in VK:
        return Result("I don't know that media action.", ok=False)
    steps = 1
    if action.startswith("volume"):
        try:
            steps = max(1, min(25, int(args.get("steps", 5)) // 2 or 1))  # each key press ≈ 2%
        except (TypeError, ValueError):
            steps = 3
    press_key(VK[action], steps)
    return Result({"playpause": "Done.", "next": "Next track.", "previous": "Previous track.",
                   "mute": "Toggled mute.", "volume_up": "Volume up.", "volume_down": "Volume down."}[action])


@skill("play_music", "Find a song/artist/video on YouTube in the browser.", 1, {"query": "song or artist"})
def play_music(args, ctx: Ctx) -> Result:
    q = str(args.get("query", "")).strip()
    if not q:
        return Result("What should I play?", ok=False)
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q))
    return Result(f"Searching YouTube for {q}.")
