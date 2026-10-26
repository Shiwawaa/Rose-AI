"""Local dashboard + API. Bound to 127.0.0.1, guarded by a per-run token and a Host check
(blocks other web pages / DNS-rebinding from driving Rose). HTTP can never raise access above APPS."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import ROOT
from .skills import REGISTRY

UI_DIR = ROOT / "ui"


class ChatIn(BaseModel):
    text: str


class LevelIn(BaseModel):
    level: int


class DevicesIn(BaseModel):
    devices: dict


def create_app(cfg: dict, state, assistant, speak_async=lambda text: None, token: str | None = None) -> FastAPI:
    token = token or secrets.token_urlsafe(24)
    port = cfg["server"]["port"]
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    app = FastAPI(title="Rose", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.token = token

    @app.middleware("http")
    async def host_guard(request: Request, call_next):
        if request.headers.get("host", "") not in allowed_hosts:
            return HTMLResponse("forbidden host", status_code=403)
        return await call_next(request)

    def auth(x_rose_token: str = Header(default="")):
        if not secrets.compare_digest(x_rose_token, token):
            raise HTTPException(status_code=401, detail="bad token")

    @app.get("/", response_class=HTMLResponse)
    def index():
        html = (UI_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__ROSE_TOKEN__", token),
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/state", dependencies=[Depends(auth)])
    def get_state(since: int = 0):
        return {**state.snapshot(), "events": state.events_since(since)}

    @app.post("/api/chat", dependencies=[Depends(auth)])
    def chat(body: ChatIn):
        reply = assistant.handle(body.text, source="chat")
        if cfg["voice"]["speak_chat_replies"] and reply["spoken"]:
            threading.Thread(target=speak_async, args=(reply["spoken"],), daemon=True).start()
        return reply

    @app.post("/api/devices", dependencies=[Depends(auth)])
    def set_devices(body: DevicesIn):
        dev = REGISTRY["device"]
        for name, props in body.devices.items():
            if isinstance(props, dict):
                dev.fn({"device": name, "set": props}, assistant.ctx)
        return {"devices": state.devices}

    @app.post("/api/level", dependencies=[Depends(auth)])
    def set_level(body: LevelIn):
        ok = state.set_level(body.level, trusted=False)
        if not ok:
            raise HTTPException(status_code=403, detail="Raising access is only possible from the tray icon.")
        return state.snapshot()

    app.mount("/", StaticFiles(directory=str(UI_DIR)), name="ui")
    return app
