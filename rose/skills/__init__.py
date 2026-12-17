"""Skill registry. Each skill declares the minimum access level it needs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..state import LEVEL_NAMES

REGISTRY: dict[str, "Skill"] = {}


@dataclass
class Ctx:
    """What a skill gets to work with."""
    state: object
    cfg: dict
    notify: Callable[[str], None] = lambda text: None   # speak/post a later message
    stop_speaking: Callable[[], None] = lambda: None
    lookup: Callable[[str], str | None] = lambda name: None  # website name → address


@dataclass
class Result:
    text: str                  # short, user-facing outcome
    followup: bool = False     # True → the brain should read `text` and answer (search, file contents…)
    ok: bool = True
    confirm: str | None = None # set by the executor when the action needs a spoken yes
    private: bool = False      # local file/command output: never send it to the cloud
    secret: bool = False       # keep this exchange out of the history the model sees


@dataclass
class Skill:
    name: str
    desc: str
    level: int
    args: dict
    fn: Callable
    confirm: Callable | None = None  # (args, ctx) -> reason str | None


def skill(name: str, desc: str, level: int = 0, args: dict | None = None, confirm: Callable | None = None):
    def deco(fn):
        REGISTRY[name] = Skill(name, desc, level, args or {}, fn, confirm)
        return fn
    return deco


def describe() -> str:
    lines = []
    for s in REGISTRY.values():
        a = ", ".join(f"{k}: {v}" for k, v in s.args.items())
        lines.append(f'- {s.name}({a}) [needs {LEVEL_NAMES[s.level]}] — {s.desc}')
    return "\n".join(lines)


def load_all():
    from . import home, media, memory, system, web  # noqa: F401  (registers skills on import)
