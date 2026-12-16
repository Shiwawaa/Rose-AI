"""Shared runtime state: devices, access level, event log. Thread-safe."""
from __future__ import annotations

import threading
import time

LEVEL_NAMES = {0: "SAFE", 1: "APPS", 2: "CODE", 3: "FULL"}


def default_devices() -> dict:
    return {
        "lights": {"state": "off", "brightness": 70, "color": "warm"},
        "neons": {"state": "off", "color": "purple", "effect": "solid"},
        "ac": {"state": "off", "temp": 22},
        "curtains": {"position": "closed"},
        "projector": {"scene": "off"},
        "tv": {"state": "off"},
    }


class State:
    def __init__(self, cfg: dict):
        self.lock = threading.RLock()
        self.cfg = cfg
        self.devices = default_devices()
        self.base_level = int(cfg["security"]["default_level"])
        self._level = self.base_level
        self.full_until = 0.0  # epoch seconds; 0 = no expiry
        self.local_only = bool(cfg["brain"]["local_only"])
        self.muted = False
        self.listening_until = 0.0  # set by tray "Talk now" / wake word
        self.activity = "idle"  # idle | listening | thinking | speaking
        self.events: list[dict] = []
        self._next_id = 1
        self.history: list[dict] = []
        self._subs: list = []

    # ── access level ───────────────────────────────────────────
    @property
    def level(self) -> int:
        with self.lock:
            if self._level == 3 and self.full_until and time.time() > self.full_until:
                self._level = self.base_level
                self.push_event("system", "Full control expired. Back to level "
                                f"{self.base_level} ({LEVEL_NAMES[self.base_level]}).")
            return self._level

    def set_level(self, level: int, *, trusted: bool) -> bool:
        """Raise/lower access. Only trusted (native tray) callers can raise it,
        never HTTP or the model."""
        level = max(0, min(3, int(level)))
        with self.lock:
            if not trusted:
                current = self.level
                if level > current:
                    return False
                if level == current:
                    return True  # no-op, so HTTP can't restart the FULL timer
            self._level = level
            if level == 3:
                mins = int(self.cfg["security"]["full_control_minutes"])
                self.full_until = time.time() + mins * 60 if mins > 0 else 0.0
            else:
                self.full_until = 0.0
            self.base_level = level if level < 3 else self.base_level
            self.push_event("system", f"Access level set to {level} ({LEVEL_NAMES[level]}).")
            self._notify()
            return True

    # ── events (feed the dashboard) ────────────────────────────
    def push_event(self, kind: str, text: str, **extra) -> int:
        with self.lock:
            eid = self._next_id
            self._next_id += 1
            self.events.append({"id": eid, "t": time.time(), "kind": kind, "text": text, **extra})
            self.events = self.events[-200:]
            return eid

    def events_since(self, since: int) -> list[dict]:
        with self.lock:
            return [e for e in self.events if e["id"] > since]

    # ── change subscription (tray refresh) ─────────────────────
    def subscribe(self, fn):
        self._subs.append(fn)

    def _notify(self):
        for fn in list(self._subs):
            try:
                fn()
            except Exception:
                pass

    def set_activity(self, a: str):
        self.activity = a
        self._notify()

    def snapshot(self) -> dict:
        lv = self.level
        return {
            "devices": self.devices,
            "level": lv,
            "level_name": LEVEL_NAMES[lv],
            "full_until": self.full_until,
            "local_only": self.local_only,
            "muted": self.muted,
            "activity": self.activity,
        }
