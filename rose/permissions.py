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
