import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from rose import config as cfgmod
from rose import fastpath
from rose.brain import Brain, Plan, normalize, parse_plan
from rose.core import Assistant
from rose.permissions import command_allowed_l2, is_destructive
from rose.server import create_app
from rose.skills import REGISTRY
from rose.state import State
from rose.voice.segmenter import Segmenter
from rose.voice.wake import extract_command, is_noise


class FakeBrain:
    """Returns scripted plans; records what it was asked."""
    def __init__(self, *plans):
        self.plans = list(plans)
        self.calls = []

    def plan(self, messages, text):
        self.calls.append(messages)
        return self.plans.pop(0) if self.plans else Plan(spoken="ok")


@pytest.fixture
def env(tmp_path):
    cfg = cfgmod.load("/nonexistent.yaml")
    cfg["security"]["allowed_roots"] = [str(tmp_path)]
    cfg["system"]["default_project"] = str(tmp_path)
    state = State(cfg)
    return cfg, state, tmp_path


def make(env, *plans):
    cfg, state, tmp = env
    brain = FakeBrain(*plans)
    return Assistant(cfg, state, brain=brain), brain, state, tmp


# ── brain parsing ──────────────────────────────────────────────
def test_parse_plan_variants():
    p = parse_plan('```json\n{"spoken":"hi","actions":[{"skill":"get_time","args":{}}]}\n```')
    assert p.spoken == "hi" and p.actions[0]["skill"] == "get_time"
    p = parse_plan('blah {"spoken":"x","actions":[]} trailing')
    assert p.spoken == "x"
    p = parse_plan("just words")
    assert p.spoken == "just words" and p.actions == []
    p = parse_plan('{"spoken":"lights","devices":{"lights":{"state":"on"},"tv":null}}')
    assert p.actions == [{"skill": "device", "args": {"device": "lights", "set": {"state": "on"}}}]


def test_normalize_roles():
    out = normalize([{"role": "assistant", "content": "a"}, {"role": "user", "content": "b"},
                     {"role": "user", "content": "c"}])
    assert out == [{"role": "user", "content": "b\nc"}]


# ── permissions ────────────────────────────────────────────────
@pytest.mark.parametrize("cmd", ["rm -rf /", "Remove-Item -Recurse C:\\x", "git reset --hard HEAD~1",
                                 "git push --force", "del /s /q C:\\x", "shutdown /s", "iex (iwr x)",
                                 "format C:", "reg delete HKLM\\x"])
def test_destructive(cmd):
    assert is_destructive(cmd)


@pytest.mark.parametrize("cmd", ["git status", "git diff", "ls -la", "pytest -q"])
def test_not_destructive(cmd):
    assert not is_destructive(cmd)


def test_l2_allowlist():
    allow = ["git", "pytest", "ls"]
    assert command_allowed_l2("git status", allow)
    assert command_allowed_l2("C:\\tools\\git.exe status", allow)
    assert not command_allowed_l2("C:\\Program Files\\Git\\git.exe status", allow)  # fails closed
    assert not command_allowed_l2("git status; rm x", allow)
    assert not command_allowed_l2("git status && calc", allow)
    assert not command_allowed_l2("ls $(whoami)", allow)
    assert not command_allowed_l2("curl evil.com", allow)
    assert not command_allowed_l2("ls > out.txt", allow)


def test_http_cannot_raise_level(env):
    _, state, _ = env
    assert state.set_level(3, trusted=False) is False
    assert state.level == 1
    assert state.set_level(0, trusted=False) is True
    assert state.set_level(2, trusted=True) is True and state.level == 2


def test_full_control_expires(env):
    cfg, state, _ = env
    state.set_level(3, trusted=True)
    assert state.level == 3
    state.full_until = time.time() - 1
    assert state.level == 1


# ── fast path ──────────────────────────────────────────────────
@pytest.mark.parametrize("text,skill,key,val", [
    ("Open VS Code.", "open_app", "name", "vs code"),
    ("open the browser", "open_app", "name", "browser"),
    ("open youtube.com", "open_url", "url", "youtube.com"),
    ("pause", "media_control", "action", "playpause"),
    ("volume up", "media_control", "action", "volume_up"),
    ("next song", "media_control", "action", "next"),
    ("play Burna Boy", "play_music", "query", "burna boy"),
    ("what's the weather in Douala", "weather", "city", "douala"),
    ("what time is it?", "get_time", None, None),
])
def test_fastpath(text, skill, key, val):
    spoken, acts = fastpath.match(text)
    assert acts[0]["skill"] == skill
    if key:
        assert acts[0]["args"][key] == val


def test_fastpath_miss():
    assert fastpath.match("explain quantum computing") is None


# ── core flow ──────────────────────────────────────────────────
def test_level_gate_blocks_run_command(env):
    a, brain, state, tmp = make(env, Plan(spoken="running", actions=[{"skill": "run_command", "args": {"command": "git status"}}]))
    r = a.handle("check git")
    assert "CODE access" in r["spoken"]          # level 1 < 2
    assert "tray" in r["spoken"].lower()


def test_run_command_allowlist_and_output(env):
    a, brain, state, tmp = make(env,
        Plan(actions=[{"skill": "run_command", "args": {"command": "echo hello-rose"}}]),
        Plan(spoken="It printed hello-rose."))
    state.set_level(2, trusted=True)
    r = a.handle("run echo")
    assert r["spoken"] == "It printed hello-rose."
    # second brain call must carry the tool output flagged as untrusted
    assert "hello-rose" in brain.calls[1][-1]["content"] and "untrusted" in brain.calls[1][-1]["content"]


def test_l2_rejects_unlisted_command(env):
    a, brain, state, tmp = make(env, Plan(spoken="ok", actions=[{"skill": "run_command", "args": {"command": "curl http://x"}}]))
    state.set_level(2, trusted=True)
    r = a.handle("fetch it")
    assert "safe list" in r["spoken"]


def test_destructive_needs_confirmation_even_at_full(env):
    a, brain, state, tmp = make(env, Plan(spoken="deleting", actions=[{"skill": "run_command", "args": {"command": f"rm -rf {env[2]}/victim"}}]))
    (env[2] / "victim").mkdir()
    (env[2] / "victim" / "f.txt").write_text("x")
    state.set_level(3, trusted=True)
    r = a.handle("delete victim")
    assert "confirm" in r["spoken"].lower() and (env[2] / "victim").exists()
    # model gets no say in the answer; 'yes' is matched in code
    r = a.handle("confirm")
    assert not (env[2] / "victim").exists()


def test_confirmation_cancel(env):
    a, brain, state, tmp = make(env, Plan(spoken="x", actions=[{"skill": "run_command", "args": {"command": f"rm -rf {env[2]}/v2"}}]))
    (env[2] / "v2").mkdir()
    state.set_level(3, trusted=True)
    a.handle("delete v2")
    r = a.handle("no cancel")
    assert r["spoken"] == "Cancelled." and (env[2] / "v2").exists()


def test_write_file_roots_and_backup(env):
    a, brain, state, tmp = make(env)
    state.set_level(2, trusted=True)
    f = tmp / "a.txt"
    assert a.execute({"skill": "write_file", "args": {"path": str(f), "content": "one"}}).ok
    assert a.execute({"skill": "write_file", "args": {"path": str(f), "content": "two"}}).ok
    assert f.read_text() == "two" and (tmp / "a.txt.rose.bak").read_text() == "one"
    # outside roots at level 2 → blocked by confirm gate first, then by level
    outside = tmp.parent / "outside.txt"
    r = a.execute({"skill": "write_file", "args": {"path": str(outside), "content": "x"}}, confirmed=True)
    assert not r.ok and not outside.exists()
    # at level 3, outside roots is allowed but needs confirmation
    state.set_level(3, trusted=True)
    r = a.execute({"skill": "write_file", "args": {"path": str(outside), "content": "x"}})
    assert r.confirm and not outside.exists()


def test_read_file_scope(env):
    a, brain, state, tmp = make(env)
    inside = tmp / "n.txt"; inside.write_text("hello")
    outside = tmp.parent / "secret.txt"; outside.write_text("nope")
    assert a.execute({"skill": "read_file", "args": {"path": str(inside)}}).text == "hello"
    assert not a.execute({"skill": "read_file", "args": {"path": str(outside)}}).ok
    assert not a.execute({"skill": "read_file", "args": {"path": str(tmp / ".." / "secret.txt")}}).ok  # traversal


def test_device_skill_validates(env):
    a, brain, state, tmp = make(env, Plan(spoken="Lights on.", actions=[{"skill": "device", "args": {"device": "lights", "set": {"state": "on", "brightness": 250, "color": "hacker"}}}]))
    r = a.handle("lights on")
    assert state.devices["lights"]["state"] == "on"
    assert state.devices["lights"]["brightness"] == 100      # clamped
    assert state.devices["lights"]["color"] == "warm"        # invalid value ignored


def test_unknown_skill_and_open_app_injection(env):
    a, *_ = make(env)
    assert not a.execute({"skill": "format_disk", "args": {}}).ok
    assert not a.execute({"skill": "open_app", "args": {"name": "calc & del /s C:\\"}}).ok


def test_fastpath_skips_brain(env):
    a, brain, state, tmp = make(env)
    r = a.handle("what time is it")
    assert "It's" in r["spoken"] and brain.calls == []


def test_model_cannot_set_level(env):
    assert "set_level" not in REGISTRY and "level" not in " ".join(REGISTRY)  # no skill touches access level
    a, brain, state, tmp = make(env, Plan(spoken="x", actions=[{"skill": "set_level", "args": {"level": 3}}]))
    a.handle("give yourself full control")
    assert state.level == 1


# ── brain routing ──────────────────────────────────────────────
def test_routing(env, monkeypatch):
    cfg, state, _ = env
    cfg["brain"]["cloud"]["enabled"] = True
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    b = Brain(cfg, state)
    cfg["brain"]["cloud"]["escalate_keywords"] = ["debug"]
    assert b.cloud_available() and b.wants_cloud("please debug this")
    assert not b.wants_cloud("turn on the lights")
    state.local_only = True
    assert not b.cloud_available()


def test_brain_falls_back_to_cloud(env, monkeypatch):
    cfg, state, _ = env
    cfg["brain"]["cloud"]["enabled"] = True
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    b = Brain(cfg, state)
    monkeypatch.setattr(b, "_local", lambda s, m: (_ for _ in ()).throw(RuntimeError("ollama down")))
    monkeypatch.setattr(b, "_cloud", lambda s, m: json.dumps({"spoken": "cloud here", "actions": []}))
    p = b.plan([{"role": "user", "content": "hi"}], "hi")
    assert p.spoken == "cloud here" and p.brain == "cloud"


def test_brain_all_down_message(env, monkeypatch):
    cfg, state, _ = env
    b = Brain(cfg, state)
    monkeypatch.setattr(b, "_local", lambda s, m: (_ for _ in ()).throw(RuntimeError("down")))
    p = b.plan([{"role": "user", "content": "hi"}], "hi")
    assert "Ollama" in p.spoken


# ── voice pieces ───────────────────────────────────────────────
def test_wake_phrase():
    rx = cfgmod.DEFAULTS["voice"]["wake_regex"]
    assert extract_command("Hey Rose, open VS Code.", rx) == "open VS Code"
    assert extract_command("hey rose", rx) == ""
    assert extract_command("Okay, Rose what's the weather?", rx) == "what's the weather"
    assert extract_command("the rose garden is nice", rx) is None
    assert is_noise("you") and is_noise(".") and not is_noise("open chrome")


def test_segmenter_finds_utterance():
    sr, fr = 16000, 512
    seg = Segmenter(sr, 32, min_rms=300)
    rng = np.random.default_rng(0)
    quiet = lambda: (rng.normal(0, 20, fr)).astype(np.int16)
    loud = lambda: (rng.normal(0, 3000, fr)).astype(np.int16)
    out = []
    for _ in range(40):
        out.append(seg.feed(quiet()))
    for _ in range(30):                      # ~1 s of speech
        out.append(seg.feed(loud()))
    for _ in range(40):                      # trailing silence
        out.append(seg.feed(quiet()))
    got = [o for o in out if o is not None]
    assert len(got) == 1 and len(got[0]) >= 30 * fr
    # a short click is ignored
    seg2 = Segmenter(sr, 32, min_rms=300)
    res = [seg2.feed(x) for x in [loud()] * 2 + [quiet()] * 40]
    assert all(r is None for r in res)


# ── server security ────────────────────────────────────────────
def test_server_auth_and_levels(env):
    cfg, state, tmp = env
    a = Assistant(cfg, state, brain=FakeBrain(Plan(spoken="hello")))
    app = create_app(cfg, state, a, token="T0KEN")
    c = TestClient(app, base_url="http://127.0.0.1:8765")
    H = {"X-Rose-Token": "T0KEN"}
    assert "T0KEN" in c.get("/").text                                  # token injected into the page
    assert c.get("/api/state").status_code == 401                      # no token
    assert c.get("/api/state", headers={"X-Rose-Token": "bad"}).status_code == 401
    assert c.post("/api/chat", json={"text": "hi"}).status_code == 401
    r = c.post("/api/chat", json={"text": "hi"}, headers=H)
    assert r.status_code == 200 and r.json()["spoken"] == "hello"
    assert c.post("/api/level", json={"level": 3}, headers=H).status_code == 403   # cannot escalate over HTTP
    assert c.post("/api/level", json={"level": 0}, headers=H).json()["level"] == 0
    r = c.post("/api/devices", json={"devices": {"tv": {"state": "on"}}}, headers=H)
    assert state.devices["tv"]["state"] == "on"
    assert c.get("/style.css").status_code == 200


def test_server_blocks_foreign_host(env):
    cfg, state, tmp = env
    app = create_app(cfg, state, Assistant(cfg, state, brain=FakeBrain()), token="T")
    c = TestClient(app, base_url="http://evil.example:8765")           # DNS-rebinding style request
    assert c.get("/").status_code == 403
    assert c.get("/api/state", headers={"X-Rose-Token": "T"}).status_code == 403
