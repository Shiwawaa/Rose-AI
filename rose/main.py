"""Entry point:  python -m rose.main  [--no-voice] [--no-tray] [--config path]"""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser

import uvicorn

from . import config as cfgmod
from .core import Assistant
from .server import create_app
from .state import State


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--no-voice", action="store_true", help="dashboard + tray only, no microphone")
    ap.add_argument("--no-tray", action="store_true", help="headless (no tray icon)")
    ap.add_argument("--open", action="store_true", help="open the dashboard on start")
    args = ap.parse_args()

    cfg = cfgmod.load(args.config)
    state = State(cfg)

    tts = None
    if cfg["voice"]["enabled"]:
        from .voice.tts import TTS
        tts = TTS(cfg)

    def speak(text: str):
        if tts:
            state.set_activity("speaking")
            tts.speak(text)
            state.set_activity("idle")

    assistant = Assistant(cfg, state, speak=speak, stop_speaking=(tts.stop if tts else None))

    host, port = cfg["server"]["host"], cfg["server"]["port"]
    app = create_app(cfg, state, assistant, speak_async=speak)
    url = f"http://localhost:{port}/"
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True, name="http").start()
    print(f"[rose] dashboard → {url}   (access level {state.level})", flush=True)

    listener = None
    if cfg["voice"]["enabled"] and not args.no_voice:
        from .voice.listener import Listener
        from .voice.stt import STT
        v = cfg["voice"]
        listener = Listener(cfg, state, assistant, STT(v["stt_model"], v["stt_language"], v["stt_compute"]), tts)
        listener.start()

    if args.open:
        time.sleep(1)
        webbrowser.open(url)

    def quit_all():
        server.should_exit = True
        if listener:
            listener.stop_flag.set()

    if not args.no_tray:
        from .tray import Tray
        Tray(cfg, state, listener, url, quit_all).run()   # blocks until "Quit Rose"
    else:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            quit_all()


if __name__ == "__main__":
    main()
