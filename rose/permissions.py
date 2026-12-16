"""Permission helpers: destructive-command detection and the level-2 allowlist."""
from __future__ import annotations

import re

DESTRUCTIVE_PATTERNS = [
    r"\brm\s+(-\w+\s+)*-\w*[rf]",          # rm -rf / rm -r / rm -f
    r"\brm\s+-\w*\s*/",                      # rm on absolute path
    r"\brmdir\b", r"\brd\s+/s", r"\bdel\b.*\s/[sqf]\b", r"\berase\b",
    r"\bremove-item\b", r"\bri\s+-r",
    r"\bformat(\.com)?\s+[a-z]:", r"\bdiskpart\b", r"\bmkfs\b", r"\bdd\s+if=",
    r"git\s+reset\s+--hard", r"git\s+clean\b", r"git\s+push\b.*(--force|\s-f\b)",
    r"git\s+branch\s+-D", r"git\s+checkout\s+--\s",
    r"\bshutdown\b", r"\brestart-computer\b", r"\bstop-computer\b",
    r"\breg\s+(delete|add|import)\b", r"\bset-executionpolicy\b",
    r"\bnet\s+user\b", r"\btakeown\b", r"\bicacls\b", r"\bchmod\s+-R\b", r"\bchown\s+-R\b",
    r">\s*/dev/", r"curl[^|]*\|\s*(sh|bash|iex|pwsh|powershell)", r"\biex\b", r"invoke-expression",
    r"-encodedcommand", r"\bsudo\b", r"\bpacman\s+-R", r"\bpip\s+uninstall\b", r"\bnpm\s+uninstall\b",
    r"\bkill(all)?\b", r"\btaskkill\b", r"\bstop-process\b",
]
_DESTRUCTIVE = [re.compile(p, re.I) for p in DESTRUCTIVE_PATTERNS]

# Anything that can chain, redirect or substitute is not "a simple command".
_CHAIN = re.compile(r"[;&|<>`]|\$\(|\$\{|\r|\n")


def is_destructive(command: str) -> bool:
    return any(p.search(command) for p in _DESTRUCTIVE)


def is_simple_command(command: str) -> bool:
    return not _CHAIN.search(command)


def command_allowed_l2(command: str, allowlist: list[str]) -> bool:
    """Level 2 may only run a single allowlisted command with no chaining."""
    command = command.strip()
    if not command or not is_simple_command(command):
        return False
    first = command.split()[0].lower()
    first = first.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]
    first = re.sub(r"\.(exe|cmd|bat)$", "", first)
    return first in {a.lower() for a in allowlist}


# ── commands that may run without asking (below FULL) ──────────
_EXPANDS = re.compile(r"[(){}$%!@~^]")          # substitution / expansion in bash, PowerShell or cmd
_UNSAFE_IN_PATH = re.compile(r"""["'*?\[\],]""")  # quoting, globs and lists can hide the real path
_GIT_READ = {"status", "log", "diff", "show"}
_GIT_FLAGS = re.compile(r"^(-s|-p|-\d+|-n\d*|--|--(short|branch|oneline|stat|staged|cached|graph|all|"
                        r"name-only|name-status|porcelain|patch))$")
_FILE_FLAGS = re.compile(r"^(--?[A-Za-z]+|-\d+)$")


def is_read_only(command: str, shell: str, path_ok) -> bool:
    """True only for a command that is clearly read-only. `path_ok(arg)` says whether a
    path argument stays inside the allowed folders. Anything unrecognised is False."""
    if not is_simple_command(command) or _EXPANDS.search(command):
        return False
    words = command.split()
    if not words:
        return False
    name, args = words[0].lower(), words[1:]   # a bare name only: ./git could be anything
    if shell == "cmd" and name not in {"dir", "type", "echo"}:
        return False                            # cmd runs a same-named file from the folder first
    if shell in {"bash", "wsl"} and "\\" in command:
        return False                            # bash reads backslashes as escapes

    def paths_ok(items, flags):
        for a in items:
            if a.startswith("-"):
                if not flags.match(a):
                    return False
                continue
            # ':' is only valid as a drive letter (blocks env:, HKLM:, rev:path)
            if _UNSAFE_IN_PATH.search(a) or ":" in re.sub(r"^[A-Za-z]:(?=[\\/])", "", a):
                return False
            if not path_ok(a):
                return False
        return True

    if name == "echo":
        return not any(c in command for c in "*?[")  # a glob would list files anywhere
    if name == "whoami":
        return True
    if name == "where":
        return not any("\\" in a or "/" in a for a in args)
    if name == "ollama":
        return args in (["list"], ["ps"])
    if name in {"ls", "dir", "cat", "type"}:
        return paths_ok(args, _FILE_FLAGS)
    if name == "git":
        return bool(args) and args[0] in _GIT_READ and paths_ok(args[1:], _GIT_FLAGS)
    return False
