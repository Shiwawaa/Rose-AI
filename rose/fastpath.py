"""Instant, no-LLM handling of the most common voice commands (keeps Rose snappy on a CPU-only laptop)."""
from __future__ import annotations

import re

_URLISH = re.compile(r"^(https?://)?[\w\-]+(\.[\w\-]+)+(/\S*)?$", re.I)


def _a(skill: str, **args) -> list[dict]:
    return [{"skill": skill, "args": args}]


def match(text: str) -> tuple[str, list[dict]] | None:
    """Return (spoken, actions) if the text is a trivial command, else None."""
    t = re.sub(r"[.!?,]+$", "", text.strip().lower())
    t = re.sub(r"^(please|rose|can you|could you)\s+", "", t)
    t = re.sub(r"\s+please$", "", t)
    t = re.sub(r"^(no|actually|wait)\b[, ]+(?=play\b)", "", t)  # changing your mind
    if t.startswith("play "):
        t = re.sub(r"\s+instead$", "", t)

    if re.fullmatch(r"(stop|cancel|be quiet|shut up|silence|enough)", t):
        return "", _a("stop_speaking")
    if re.fullmatch(r"stop (the |this )?(music|song|video)", t):
        return "", _a("media_control", action="stop")
    if re.fullmatch(r"(what('?s| is) the time|what time is it|time)", t):
        return "", _a("get_time")
    if re.fullmatch(r"(pause|resume|play|pause (the )?(music|song|video)|play (the )?(music|song)|resume (the )?(music|song))", t):
        return "", _a("media_control", action="playpause")
    if re.fullmatch(r"(next|skip)( (song|track))?", t):
        return "", _a("media_control", action="next")
    if re.fullmatch(r"(previous|go back)( (song|track))?", t):
        return "", _a("media_control", action="previous")
    if re.fullmatch(r"(un)?mute( (the )?(sound|volume|audio))?", t):
        return "", _a("media_control", action="mute")
    m = re.fullmatch(r"(volume|turn it|turn the volume) (up|down)", t)
    if m:
        return "", _a("media_control", action="volume_" + m.group(2))
    m = re.fullmatch(r"(?:open|launch|start|go to) youtube,? (?:and )?play (.+?)", t)
    if m:
        return "", _a("play_music", query=m.group(1))
    m = re.fullmatch(r"(?:open|launch|start|go to) (.+)", t)
    if m:
        target = re.sub(r"^(the|my)\s+", "", m.group(1)).strip()
        if target.endswith((".html", ".htm")) and not target.startswith("http"):
            return None  # a local page: let the brain find it and use open_file
        if _URLISH.match(target):
            return "", _a("open_url", url=target)
        if len(target.split()) > 3 or " and " in f" {target} ":
            return None  # more than a name: let the brain work it out
        return "", _a("open_app", name=target)
    m = re.fullmatch(r"play (.+?)( on youtube)?", t)
    if m:
        return "", _a("play_music", query=m.group(1))
    m = re.fullmatch(r"(?:what('?s| is) the )?weather(?: in (.+))?", t)
    if m:
        return "", _a("weather", city=(m.group(2) or ""))
    return None
