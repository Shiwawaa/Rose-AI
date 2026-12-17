"""PC skills: open apps/URLs, find/read/write files, run commands, hand coding to OpenCode."""
from __future__ import annotations

import datetime as dt
import os
import re
import shlex
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path, PureWindowsPath

from ..platform import backend
from ..permissions import command_allowed_l2, is_destructive, is_read_only
from . import Ctx, Result, skill

IS_WIN = sys.platform.startswith("win")
_SAFE_APP = re.compile(r"^[\w .\-+:]+$")


# ── helpers ────────────────────────────────────────────────────
def _roots(ctx: Ctx) -> list[Path]:
    return [Path(r) for r in ctx.cfg["security"]["allowed_roots"] if r]


def _inside_roots(path: Path, ctx: Ctx) -> bool:
    try:
        rp = path.resolve()
    except OSError:
        return False
    for r in _roots(ctx):
        try:
            rp.relative_to(r.resolve())
            return True
        except ValueError:
            continue
    return False


def _truncate(s: str, n: int = 3000) -> str:
    s = s.strip()
    return s if len(s) <= n else s[:n] + f"\n…[truncated {len(s) - n} chars]"


def _open_target(target: str):
    if IS_WIN:
        os.startfile(target)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ── skills ─────────────────────────────────────────────────────
@skill("get_time", "Current date and time.", 0)
def get_time(args, ctx: Ctx) -> Result:
    now = dt.datetime.now()
    return Result(now.strftime("It's %I:%M %p on %A, %d %B %Y."))


@skill("stop_speaking", "Stop talking immediately.", 0)
def stop_speaking(args, ctx: Ctx) -> Result:
    ctx.stop_speaking()
    return Result("")


def _lookup(table: dict, name: str):
    return {k.lower(): v for k, v in table.items()}.get(name.strip().lower())


def is_known_name(name: str, cfg: dict) -> bool:
    system = cfg["system"]
    return bool(_lookup(system["apps"], name) or _lookup(system["sites"], name))


@skill("open_app", "Launch an application by its spoken name.", 1, {"name": "app name, e.g. 'vs code'"})
def open_app(args, ctx: Ctx) -> Result:
    name = str(args.get("name", "")).strip()
    if not name or not _SAFE_APP.match(name):
        return Result("I can't launch that name.", ok=False)
    target = _lookup(ctx.cfg["system"]["apps"], name)
    if not target:
        site = _lookup(ctx.cfg["system"]["sites"], name)
        if site:
            opened = open_url({"url": site}, ctx)
            return Result(f"Opening {name}.") if opened.ok else opened
        return Result(f"{name} isn't in my app list. Add it under system.apps in your config first.", ok=False)
    try:
        if IS_WIN:
            subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
        else:
            subprocess.Popen([target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)  # the app outlives Rose
        return Result(f"Opening {name}.")
    except Exception as e:
        return Result(f"Couldn't open {name}: {e}", ok=False)


@skill("open_url", "Open a web page in the default browser.", 1, {"url": "http(s) URL"})
def open_url(args, ctx: Ctx) -> Result:
    url = str(args.get("url", "")).strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    if not re.match(r"^https?://[^\s]+$", url, re.I):
        return Result("That doesn't look like a web address.", ok=False)
    webbrowser.open(url)
    return Result(f"Opening {url}.")


@skill("open_file", "Open a local .html file (for example an app you just wrote) in the browser.", 1,
       {"path": "absolute path to the .html file"})
def open_file(args, ctx: Ctx) -> Result:
    p = Path(str(args.get("path", ""))).expanduser()
    if not _inside_roots(p, ctx):
        return Result("That file is outside my allowed folders.", ok=False)
    p = p.resolve()
    if p.suffix.lower() not in (".html", ".htm"):
        return Result("I only open HTML pages this way.", ok=False)
    if not p.is_file():
        return Result(f"{p.name} doesn't exist.", ok=False)
    browser = ctx.cfg["system"]["apps"].get("browser")
    try:
        if browser and not IS_WIN:
            subprocess.Popen([browser, p.as_uri()], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        else:
            webbrowser.open(p.as_uri())
    except OSError as e:
        return Result(f"Couldn't open {p.name}: {e}", ok=False)
    return Result(f"Opening {p.name}.")


@skill("find_files", "Search file names inside the allowed project folders.", 1,
       {"query": "part of the file name", "folder": "optional sub-folder"})
def find_files(args, ctx: Ctx) -> Result:
    q = str(args.get("query", "")).lower().strip()
    if not q:
        return Result("What should I look for?", ok=False)
    roots = _roots(ctx)
    if args.get("folder"):
        f = Path(str(args["folder"]))
        if _inside_roots(f, ctx) or ctx.state.level >= 3:
            roots = [f]
    hits: list[str] = []
    skip = {".git", "node_modules", "__pycache__", ".venv", "venv"}
    for r in roots:
        if not r.exists():
            continue
        for dirpath, dirs, files in os.walk(r):
            dirs[:] = [d for d in dirs if d not in skip]
            for fn in files:
                if q in fn.lower():
                    hits.append(str(Path(dirpath) / fn))
                    if len(hits) >= 15:
                        break
            if len(hits) >= 15:
                break
    if not hits:
        return Result(f"No files matching '{q}'.")
    return Result("Found:\n" + "\n".join(hits), followup=True, private=True)


@skill("read_file", "Read a text file (first 4000 chars).", 1, {"path": "absolute path"})
def read_file(args, ctx: Ctx) -> Result:
    p = Path(str(args.get("path", "")))
    if ctx.state.level < 3 and not _inside_roots(p, ctx):
        return Result("That file is outside my allowed folders. Full control would be needed.", ok=False)
    try:
        return Result(_truncate(p.read_text(encoding="utf-8", errors="replace"), 4000), followup=True, private=True)
    except Exception as e:
        return Result(f"Couldn't read it: {e}", ok=False)


def _in_git_dir(path: Path) -> bool:
    """Git config and hooks can make a harmless-looking git command run programs."""
    return any(part.rstrip(". ").lower() == ".git" for part in path.resolve().parts)


def _write_confirm(args, ctx: Ctx):
    p = Path(str(args.get("path", "")))
    if not _inside_roots(p, ctx):
        return f"write to {p}, which is outside your project folders"
    return None


@skill("write_file", "Create or overwrite a text file (existing file is backed up as .rose.bak).", 2,
       {"path": "absolute path", "content": "full file text"}, confirm=_write_confirm)
def write_file(args, ctx: Ctx) -> Result:
    p = Path(str(args.get("path", "")))
    if ctx.state.level < 3 and not _inside_roots(p, ctx):
        return Result("Outside my allowed folders — that needs full control.", ok=False)
    if ctx.state.level < 3 and _in_git_dir(p):
        return Result("Writing inside a .git folder needs full control.", ok=False)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            p.with_suffix(p.suffix + ".rose.bak").write_bytes(p.read_bytes())
        p.write_text(str(args.get("content", "")), encoding="utf-8")
        return Result(f"Wrote {p.name}.")
    except Exception as e:
        return Result(f"Couldn't write it: {e}", ok=False)


def _command_cwd(args, ctx: Ctx) -> str | None:
    cwd = args.get("cwd") or ctx.cfg["system"]["default_project"] or None
    return str(cwd) if cwd and Path(str(cwd)).exists() else None


def _cmd_confirm(args, ctx: Ctx):
    c = str(args.get("command", "")).strip()
    if is_destructive(c):
        return f"run: {c}"
    allow = ctx.cfg["security"]["l2_command_allowlist"]
    if ctx.state.level >= 3 or not command_allowed_l2(c, allow):
        return None  # FULL runs it; below FULL an unlisted command is refused by the skill
    cwd = Path(_command_cwd(args, ctx) or ".")
    if _inside_roots(cwd, ctx) and is_read_only(c, _shell(args, ctx), lambda a: _inside_roots(cwd / a, ctx)):
        return None
    return f"run: {c}"


def _shell(args, ctx: Ctx) -> str:
    """The shell that will really run the command (always bash outside Windows)."""
    if not IS_WIN:
        return "bash"
    return str(args.get("shell") or ctx.cfg["system"]["shell"]).lower()


@skill("run_command", "Run a terminal command and return its output.", 2,
       {"command": "the command", "shell": "Windows only: powershell | cmd | wsl (optional)", "cwd": "optional folder"},
       confirm=_cmd_confirm)
def run_command(args, ctx: Ctx) -> Result:
    cmd = str(args.get("command", "")).strip()
    if not cmd:
        return Result("What command?", ok=False)
    level = ctx.state.level
    if level < 3 and not command_allowed_l2(cmd, ctx.cfg["security"]["l2_command_allowlist"]):
        return Result("That command isn't on my safe list. It needs full control.", ok=False)
    cwd = _command_cwd(args, ctx)
    argv = backend.shell_argv(_shell(args, ctx), cmd, ctx.cfg)
    try:
        cp = subprocess.run(argv, capture_output=True, text=True, cwd=cwd,
                            timeout=int(ctx.cfg["security"]["command_timeout_s"]))
        out = (cp.stdout or "") + (("\n" + cp.stderr) if cp.stderr else "")
        return Result(f"exit {cp.returncode}\n{_truncate(out)}", followup=True, private=True, ok=cp.returncode == 0)
    except subprocess.TimeoutExpired:
        return Result("The command timed out.", ok=False)
    except Exception as e:
        return Result(f"Couldn't run it: {e}", ok=False)


@skill("opencode_task", "Hand ONE small, explicit coding task to OpenCode (runs in the background).", 2,
       {"task": "exact instruction with file paths and success check", "project": "optional project folder"},
       confirm=lambda args, ctx: f"hand this to OpenCode: {str(args.get('task', ''))[:200]}")
def opencode_task(args, ctx: Ctx) -> Result:
    task = str(args.get("task", "")).strip()
    if not task:
        return Result("What should OpenCode do?", ok=False)
    project = str(args.get("project") or ctx.cfg["system"]["default_project"] or "")
    if project and ctx.state.level < 3 and not _inside_roots(Path(project), ctx):
        return Result("That project is outside my allowed folders.", ok=False)
    folder = shlex.quote(backend.agent_dir(project)) if project else "~"
    inner = f"cd {folder} && {ctx.cfg['system']['opencode_cmd']} {shlex.quote(task)}"
    argv = backend.agent_argv(inner, ctx.cfg)

    def work():
        try:
            cp = subprocess.run(argv, capture_output=True, text=True, timeout=900)
            tail = _truncate((cp.stdout or cp.stderr or "").strip(), 600)
            ctx.notify(f"OpenCode finished (exit {cp.returncode}). {tail}")
        except Exception as e:
            ctx.notify(f"OpenCode failed: {e}")

    threading.Thread(target=work, daemon=True, name="opencode").start()
    return Result("OpenCode is on it. I'll tell you when it's done.")
