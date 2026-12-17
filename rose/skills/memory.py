"""Remember, recall, forget, and pick up a coding session where you left it."""
from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path

from .. import apps
from ..memory import Memory, looks_secret
from ..platform import backend
from . import Ctx, Result, skill
from .system import _inside_roots


def _memory(ctx: Ctx) -> Memory:
    return Memory(ctx.cfg["memory"]["path"])


@skill("remember", "Save a fact the user asks you to remember.", 0, {"text": "the fact"})
def remember(args, ctx: Ctx) -> Result:
    text = str(args.get("text", "")).strip()
    if not text:
        return Result("What should I remember?", ok=False)
    if looks_secret(text):
        return Result("That looks like a password or key, so I won't save it.", ok=False, secret=True)
    _memory(ctx).add(text[:300])
    return Result(f"I'll remember that: {text[:300]}.")


@skill("recall", "List saved facts, optionally about something.", 0, {"query": "optional topic"})
def recall(args, ctx: Ctx) -> Result:
    found = _memory(ctx).facts(str(args.get("query", "")).strip())
    if not found:
        return Result("I have nothing saved about that." if args.get("query") else "I haven't saved anything yet.")
    more = f" …and {len(found) - 10} more." if len(found) > 10 else ""
    return Result("I remember: " + "; ".join(found[-10:]) + "." + more)


def _to_forget(args, ctx: Ctx) -> list[str]:
    query = str(args.get("query", "")).strip()
    if query.lower() in ("everything", "all", "all of it"):
        return _memory(ctx).facts()
    return _memory(ctx).facts(query) if query else []


def _forget_confirm(args, ctx: Ctx):
    found = _to_forget(args, ctx)
    everything = str(args.get("query", "")).strip().lower() in ("everything", "all", "all of it")
    if len(found) > 1 or (found and everything):
        return f"forget {len(found)} saved things: " + "; ".join(found)[:200]
    return None


@skill("forget", "Delete saved facts matching a topic.", 0, {"query": "topic, or 'everything'"},
       confirm=_forget_confirm)
def forget(args, ctx: Ctx) -> Result:
    found = _to_forget(args, ctx)
    if not found:
        return Result("I have nothing saved like that.", ok=False)
    _memory(ctx).delete(found)
    return Result("Forgotten: " + "; ".join(found) + ".")


# ── coding sessions ────────────────────────────────────────────
def _project(name: str, ctx: Ctx) -> Path | None:
    """A folder under the allowed folders, by spoken name; else the current or default project."""
    if name:
        for root in ctx.cfg["security"]["allowed_roots"]:
            for d in sorted(Path(root).glob("*")):
                if d.is_dir() and apps.norm(d.name) == apps.norm(name) and _inside_roots(d, ctx):
                    return d
        return None
    for candidate in (_memory(ctx).project(), ctx.cfg["system"]["default_project"]):
        if candidate and Path(candidate).is_dir() and _inside_roots(Path(candidate), ctx):
            return Path(candidate)
    return None


def _git_summary(folder: Path) -> str:
    """Fixed read-only git commands; fsmonitor off so repository config can't run a program."""
    def git(*args) -> str:
        cp = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), *args],
                            capture_output=True, text=True, timeout=10)
        # only trailing space: status lines can begin with one
        return cp.stdout.rstrip() if cp.returncode == 0 else ""
    try:
        branch = git("branch", "--show-current")
        changed = [line[3:] for line in git("status", "--porcelain").splitlines()]
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if not branch:
        return ""
    if not changed:
        return f"Branch {branch}, nothing uncommitted."
    names = ", ".join(changed[:4]) + (" and more" if len(changed) > 4 else "")
    return f"Branch {branch}, {len(changed)} changed: {names}."


@skill("finish_session", "The user is done working: save a note for next time.", 1,
       {"note": "what to do next", "project": "optional folder name"})
def finish_session(args, ctx: Ctx) -> Result:
    folder = _project(str(args.get("project", "")).strip(), ctx)
    if not folder:
        return Result("I can't find that project.", ok=False, secret=True)
    note = str(args.get("note", "")).strip()
    if looks_secret(note):
        return Result("That note looks like it holds a password or key, so I won't save it.", ok=False, secret=True)
    state = _git_summary(folder)
    _memory(ctx).add_note(str(folder), " ".join(x for x in (note.rstrip(".") + "." if note else "", state) if x))
    return Result(f"Saved for {folder.name}. See you next time.", secret=True)


@skill("start_session", "Start working: open a project and recap where the user stopped.", 1,
       {"project": "optional folder name"})
def start_session(args, ctx: Ctx) -> Result:
    name = str(args.get("project", "")).strip()
    folder = _project(name, ctx)
    if not folder:
        return Result(f"I can't find a project called {name}." if name else "Which project?", ok=False, secret=True)
    _memory(ctx).set_project(str(folder))
    parts = []
    editor = apps.find("vs code", backend.installed_apps())
    if editor:
        backend.launch(editor, str(folder))
        parts.append(f"Opening {folder.name}.")
    note = _memory(ctx).last_note(str(folder))
    if note:
        when = dt.datetime.fromtimestamp(note[2]).strftime("%A %d %B")
        parts.append(f"Note from {when}: {note[1] or 'nothing written'}")
    else:
        parts.append(f"No earlier note for {folder.name}.")
    now = _git_summary(folder)
    if now and not (note and now in note[1]):  # say it once if nothing changed since
        parts.append("Now: " + now)
    return Result(" ".join(parts), secret=True)
