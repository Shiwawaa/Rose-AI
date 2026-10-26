"""Wake-phrase detection on transcribed text (works with any phrase, no training needed)."""
from __future__ import annotations

import re

# whisper often adds punctuation/case noise and a few hallucinated phrases on silence
_HALLU = {"you", "thank you", "thanks for watching", "bye", "so", "the", "uh", "um", "hmm", "."}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def is_noise(text: str) -> bool:
    t = re.sub(r"[^\w ]", "", clean(text).lower()).strip()
    return len(t) < 2 or t in _HALLU


def extract_command(text: str, wake_regex: str) -> str | None:
    """None → no wake phrase. '' → wake phrase only. 'xyz' → command after the wake phrase."""
    t = clean(text)
    m = re.search(wake_regex, t, re.I)
    if not m:
        return None
    rest = t[m.end():].strip(" ,.!?-:;")
    return rest
