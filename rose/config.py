"""Config loading: config.yaml deep-merged over built-in defaults."""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: dict = {
    "user_name": "Andy",
    "timezone_city": "Yaoundé",
    "brain": {
        "local": {"url": "http://localhost:11434", "model": "qwen2.5:3b", "num_ctx": 8192, "timeout_s": 120},
        "cloud": {
            "enabled": False,
            "provider": "anthropic",  # anthropic | gemini
            "model": "claude-sonnet-5-5",
            "api_key_env": "ANTHROPIC_API_KEY",
            "escalate_min_chars": 350,
            "escalate_keywords": [],
        },
        "local_only": False,
    },
    "voice": {
        "enabled": True,
        "wake_regex": r"\b(hey|hay|hi|ok|okay|yo)[ ,.!]+(rose|rows|roz|rosa|ross|rosie)\b",
        "followup_s": 8,
        "stt_model": "base.en",
        "stt_language": "en",
        "stt_compute": "int8",
        "tts_backend": "sapi",
        "tts_voice_hint": "",
        "tts_rate": 1,
        "piper_exe": "piper",
        "piper_model": "",
        "speak_chat_replies": True,
        "min_rms": 350,
        "mic_device": None,
    },
    "security": {
        "default_level": 1,
        "full_control_minutes": 30,
        "allowed_roots": [],
        "l2_command_allowlist": ["git", "pytest", "dir", "ls", "type", "cat", "echo"],
        "command_timeout_s": 60,
    },
    "system": {
        "shell": "powershell",
        "wsl_distro": "archlinux",
        "opencode_cmd": "opencode run",
        "default_project": "",
        "workspace": "",  # where new apps are written; default_project if empty
        "apps": {},
        "sites": {},  # spoken name → web address
    },
    "server": {"host": "127.0.0.1", "port": 8765},
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _read(p: Path) -> dict:
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def _expand(cfg: dict) -> dict:
    """Allow ~ in folders, and paths to Piper relative to the project."""
    home = os.path.expanduser
    sec, system, voice = cfg["security"], cfg["system"], cfg["voice"]
    sec["allowed_roots"] = [home(r) for r in sec["allowed_roots"]]
    system["default_project"] = home(system["default_project"])
    system["workspace"] = home(system["workspace"])
    for key in ("piper_exe", "piper_model"):
        value = home(voice[key])
        if "/" in value and not os.path.isabs(value):
            value = str(ROOT / value)
        voice[key] = value
    return cfg


def load(path: str | Path | None = None) -> dict:
    """Defaults ← config.yaml ← config.linux.yaml (on Linux). An explicit path is used alone."""
    if path:
        return _expand(_merge(DEFAULTS, _read(Path(path))))
    user = _read(ROOT / "config.yaml")
    if sys.platform.startswith("linux"):
        over = _read(ROOT / "config.linux.yaml")
        if "apps" in over.get("system", {}):
            user.get("system", {}).pop("apps", None)  # replace the Windows app list, don't mix
        user = _merge(user, over)
    return _expand(_merge(DEFAULTS, user))
