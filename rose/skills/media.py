"""Media and volume control (the OS specifics are in rose/platform)."""
from __future__ import annotations

import urllib.parse
import webbrowser

from ..platform import backend
from . import Ctx, Result, skill

ACTIONS = {"playpause": "Done.", "next": "Next track.", "previous": "Previous track.",
           "mute": "Toggled mute.", "volume_up": "Volume up.", "volume_down": "Volume down."}


@skill("media_control", "Control whatever is playing and the system volume.", 0,
       {"action": "playpause | next | previous | mute | volume_up | volume_down", "steps": "volume change in percent (default 5)"})
def media_control(args, ctx: Ctx) -> Result:
    action = str(args.get("action", "")).lower()
    if action not in ACTIONS:
        return Result("I don't know that media action.", ok=False)
    try:
        percent = max(1, min(50, int(args.get("steps", 5))))
    except (TypeError, ValueError):
        percent = 5
    error = backend.media(action, percent)
    if error:
        return Result(error, ok=False)
    return Result(ACTIONS[action])


@skill("play_music", "Find a song/artist/video on YouTube in the browser.", 1, {"query": "song or artist"})
def play_music(args, ctx: Ctx) -> Result:
    q = str(args.get("query", "")).strip()
    if not q:
        return Result("What should I play?", ok=False)
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q))
    return Result(f"Searching YouTube for {q}.")
