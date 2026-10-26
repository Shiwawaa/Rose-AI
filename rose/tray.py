"""System-tray control surface. This is the ONLY place access can be raised above APPS."""
from __future__ import annotations

import time
import webbrowser

import pystray
from PIL import Image, ImageDraw

from .state import LEVEL_NAMES

COLORS = {"idle": (0, 212, 255), "listening": (255, 154, 60), "thinking": (199, 125, 255),
          "speaking": (0, 230, 118), "muted": (110, 110, 120), "full": (255, 75, 110)}


def make_icon(color) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=(9, 13, 21, 255), outline=color + (255,), width=4)
    d.ellipse((22, 22, 42, 42), fill=color + (255,))
    return img


class Tray:
    def __init__(self, cfg, state, listener, url: str, on_quit):
        self.cfg, self.state, self.listener, self.url, self.on_quit = cfg, state, listener, url, on_quit
        self.icon = pystray.Icon("rose", make_icon(COLORS["idle"]), "Rose", self._menu())
        state.subscribe(self.refresh)

    # ── menu ───────────────────────────────────────────────────
    def _level_item(self, lv: int):
        label = f"{lv} · {LEVEL_NAMES[lv]}"
        if lv == 3:
            label += f" — FULL CONTROL ({self.cfg['security']['full_control_minutes']} min)"
        return pystray.MenuItem(label, lambda *_: self.state.set_level(lv, trusted=True),
                                checked=lambda _i, lv=lv: self.state.level == lv, radio=True)

    def _menu(self):
        return pystray.Menu(
            pystray.MenuItem("Talk now", lambda *_: self.listener.open_window(10) if self.listener else None,
                             default=True),
            pystray.MenuItem("Open dashboard", lambda *_: webbrowser.open(self.url)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Access level", pystray.Menu(*[self._level_item(i) for i in range(4)])),
            pystray.MenuItem("Local only (no cloud)", self._toggle_local, checked=lambda _i: self.state.local_only),
            pystray.MenuItem("Mute microphone", self._toggle_mute, checked=lambda _i: self.state.muted),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Rose", lambda *_: self._quit()),
        )

    def _toggle_local(self, *_):
        self.state.local_only = not self.state.local_only
        self.refresh()

    def _toggle_mute(self, *_):
        self.state.muted = not self.state.muted
        self.refresh()

    def _quit(self):
        self.on_quit()
        self.icon.stop()

    # ── icon colour = what Rose is doing ───────────────────────
    def refresh(self):
        s = self.state
        if s.muted:
            key = "muted"
        elif s.level == 3:
            key = "full"
        elif s.activity in COLORS and s.activity != "idle":
            key = s.activity
        elif self.listener and time.time() < self.listener.awake_until:
            key = "listening"
        else:
            key = "idle"
        try:
            self.icon.icon = make_icon(COLORS[key])
            self.icon.title = f"Rose — {s.activity} · access {LEVEL_NAMES[s.level]}" + (" · local only" if s.local_only else "")
            self.icon.update_menu()
        except Exception:
            pass

    def run(self):
        self.icon.run()
