"""Media and volume control (the OS specifics are in rose/platform)."""
from __future__ import annotations

import re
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


def top_video(query: str) -> tuple[str, str] | None:
    """(video id, title) of the first YouTube result. Searches only, downloads nothing."""
    try:
        from yt_dlp import YoutubeDL
        with YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True,
                        "socket_timeout": 10}) as yt:
            first = yt.extract_info(f"ytsearch1:{query}", download=False)["entries"][0]
        video, title = first["id"], first.get("title") or query
    except Exception as e:  # not installed, offline, YouTube changed, no results
        print(f"[rose] song lookup failed: {e}", flush=True)
        return None
    return (video, title) if re.fullmatch(r"[\w-]{11}", video) else None


@skill("play_music", "Play a song, artist or video on YouTube.", 1, {"query": "song and artist"})
def play_music(args, ctx: Ctx) -> Result:
    q = str(args.get("query", "")).strip()
    if not q:
        return Result("What should I play?", ok=False)
    found = top_video(q)
    if found:
        webbrowser.open("https://www.youtube.com/watch?v=" + found[0])
        return Result(f"Playing {found[1]}.")
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q))
    return Result(f"I couldn't start it, so here are YouTube's results for {q}.")
