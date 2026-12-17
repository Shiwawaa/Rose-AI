"""Instant, no-LLM handling of the most common voice commands (keeps Rose snappy on a CPU-only laptop)."""
from __future__ import annotations

import re

_URLISH = re.compile(r"^(https?://)?[\w\-]+(\.[\w\-]+)+(/\S*)?$", re.I)


def _a(skill: str, **args) -> list[dict]:
    return [{"skill": skill, "args": args}]


def _memory_command(text: str) -> list[dict] | None:
    """Matched on the original wording, so saved text keeps its capitals."""
    t = re.sub(r"[.!?,]+$", "", text.strip().replace("\u2019", "'"))
    t = re.sub(r"^((please|rose|can you|could you)[, ]+)+", "", t, flags=re.I)

    def m(pattern):
        return re.fullmatch(pattern, t, re.I)

    if got := m(r"remember(?: that)? (.+)"):
        return _a("remember", text=got.group(1))
    if got := m(r"what do you (?:remember|know about me)(?: about (.+))?"):
        return _a("recall", query=got.group(1) or "")
    if (got := m(r"forget (?:about )?(.+)")) and got.group(1).lower() not in ("it", "that", "this"):
        return _a("forget", query=got.group(1))
    if got := m(r"(?:i'm|i am|im) done(?: for (?:today|now|the day))?"
                r"(?:\s*[,.;:-]\s*(.+)|\s+((?:next|tomorrow)\b.+))?"):
        return _a("finish_session", note=got.group(1) or got.group(2) or "")
    if got := m(r"let'?s (?:get to )?work(?: on ([\w .\-]+))?"):
        name = got.group(1) or ""
        if len(name.split()) <= 3:
            return _a("start_session", project=name)
    return None


def match(text: str) -> tuple[str, list[dict]] | None:
    """Return (spoken, actions) if the text is a trivial command, else None."""
    memory = _memory_command(text)
    if memory:
        return "", memory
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
