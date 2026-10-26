"""Config loading: config.yaml deep-merged over built-in defaults."""
from __future__ import annotations

import copy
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
        "apps": {},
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


def load(path: str | Path | None = None) -> dict:
    p = Path(path) if path else ROOT / "config.yaml"
    user = {}
    if p.exists():
        user = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return _merge(DEFAULTS, user)
