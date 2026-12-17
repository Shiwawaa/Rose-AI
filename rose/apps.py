"""Find an installed app by the name a person would say. Deliberately strict: a name that
doesn't clearly match returns None, so Rose opens the web instead of guessing a program."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class App:
    name: str                       # as shown in the app menu
    target: str                     # what the OS layer launches
    ident: str = ""                 # e.g. "org.kde.dolphin"
    generic: str = ""               # e.g. "File Manager"
    categories: tuple[str, ...] = ()


# spoken nickname → app names it may mean
NICKNAMES = {
    "vscode": ("visualstudiocode", "codeoss", "code", "vscodium"),
    "code": ("visualstudiocode", "codeoss", "vscodium"),
    "chrome": ("googlechrome", "chromium"),
    "files": ("filemanager", "fileexplorer"),
}
# spoken kind of app → menu category
KINDS = {
    "browser": "WebBrowser", "webbrowser": "WebBrowser", "terminal": "TerminalEmulator",
    "filemanager": "FileManager", "files": "FileManager", "explorer": "FileManager",
    "texteditor": "TextEditor", "calculator": "Calculator",
}


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find(spoken: str, apps: list[App], default_browser: str = "") -> App | None:
    want = norm(spoken)
    if not want:
        return None
    apps = sorted(apps, key=lambda a: a.name.lower())
    by_name = {norm(a.name): a for a in reversed(apps)}
    for candidate in (want, *NICKNAMES.get(want, ())):
        if candidate in by_name:
            return by_name[candidate]
    for a in apps:
        if want in (norm(a.ident), norm(a.ident.rsplit(".", 1)[-1])):
            return a
    if want in by_name_without_suite(apps):
        return by_name_without_suite(apps)[want]
    kind = KINDS.get(want)
    if kind:
        matches = [a for a in apps if kind in a.categories]
        if kind == "WebBrowser":
            matches.sort(key=lambda a: a.ident != default_browser)
        if matches:
            return matches[0]
    generic = [a for a in apps if norm(a.generic) == want]
    return generic[0] if len(generic) == 1 else None


def by_name_without_suite(apps: list[App]) -> dict[str, App]:
    """'writer' → LibreOffice Writer."""
    return {norm(a.name[len("LibreOffice "):]): a for a in apps if a.name.startswith("LibreOffice ")}
