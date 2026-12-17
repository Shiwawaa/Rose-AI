# ROSE_DEV_LOG.md — Live handoff & changelog

> **Purpose:** self-contained state of the Rose project so any AI agent (Claude, OpenCode, …) can continue without a recap.
> **Rule:** every file created / modified / refactored gets an entry in the *Changelog* (newest first): **Files · What changed · Why**.
> **Last updated:** 2026-10-19 · **Current phase:** Phase 1 complete; daemon unpacked in `Rose/` (user confirmed by screenshot 2026-10-13) → P2b on-PC verification pending.

---

## 1. Project goal

Rose = personal, Jarvis-style AI assistant for **Andy (Ndinga Anaba Andy Miguel)**, CS student, Yaoundé. Must be:
- reachable **outside a chat window** (always-on, wake phrase "Hey Rose", spoken replies, tray icon);
- **hybrid brain**: local Ollama by default (private, uncensored model), cloud model only for hard requests / when local fails;
- able to control the PC (open apps/files, run commands, hand coding tasks to OpenCode, web search, media);
- **user-toggled access levels** up to full control; only the user can raise access;
- later: persistent memory, user's own cloned voice (Piper), real smart-room hardware.

## 2. Environment (facts, as stated by the user / observed)

| Item | Value |
|---|---|
| Machine | HP ProBook/EliteBook 650 G4, Core i5 7th gen, **16 GB DDR4** (user updated from 8), 256 GB NVMe, **no GPU** |
| OS | Windows 11 Pro; **WSL2 distro `archlinux`**; commands from OpenCode run in WSL (Linux), not PowerShell |
| Project path (Windows) | `C:\Users\andym\Documents\Projects\Rose` |
| Project path (WSL) | `/mnt/c/Users/andym/Documents/Projects/Rose` — always use absolute `/mnt/c/...` paths with OpenCode |
| Sibling projects | `Amg` (main Python project), `Python course` |
| Ollama | Windows desktop app, localhost:11434, model `qwen2.5-3b-abliterated:latest` (Modelfile `Qwen2-3B`, num_ctx 8192) |
| OpenCode | v1.18.34 in WSL (reported healthy 2026-10-13); models: `opencode/mimo-v2.6-flash-free` (default), `ollama/qwen2.5-3b` |
| Python | WSL has **3.14.7**. Windows: **use 3.12** — 3.14 broke the audio/AI deps (isair/jarvis, faster-whisper/ctranslate2) in an earlier attempt |
| Editor/shell | VS Code, PowerShell (Windows) |
| Not present in WSL | `ollama` CLI (it lives on Windows) |

**Working agreement (user preference):** Claude = architect/orchestrator (design, review, security, debugging strategy); OpenCode = execution (edits, installs, tests, searches). One small explicit task at a time, verify results before continuing, **ask before destructive actions** (delete, git reset/force-push, config/credentials, anything outside the projects folder), stop and report exact errors instead of retrying in loops. Setup guides: each step followed directly by its exact command/code.

## 3. Phase 1 audit — what is in `Rose/` today (2026-10-13)

Directory contains exactly **4 files** (2337 lines), no git repo, no manifests, no venv, no `.env.example`, no tests:

| File | Lines | Role |
|---|---|---|
| `index.html` | 137 | Static shell: header with status LED + device dots, CHAT and CONTROLS tabs, scene chips, input bar + mic button |
| `style.css` | 785 | Dark "Jarvis" theme, animations, device cards |
| `app.js` | 821 | Vanilla-JS app: `State`, `Router`, `VoiceEngine`, `API`, `Controls`, `UI`, `App` modules |
| `Rose.jsx` | 594 | Same app re-implemented as a single React component (duplicate logic; was the claude.ai-artifact preview) |

**Stack:** pure front-end (HTML/CSS/vanilla JS + a React duplicate). No backend.
**AI engine:** `API.call()` POSTs straight to `https://api.anthropic.com/v1/messages` (model `claude-sonnet-4-20250514`, web-search tool) — no API key, so it only worked inside the claude.ai preview sandbox. Comments say "swap to Ollama /api/chat for production".
**Voice:** browser Web Speech API (`SpeechRecognition` / `speechSynthesis`) — works only while the tab is open and the mic button is pressed (Chrome/Edge).
**Devices:** lights, neons, AC, curtains, projector, TV — **simulated** state in JS; no hardware integration.

### 3.1 Bottlenecks / technical debt found
1. **No backend** → nothing can run commands, touch files, keep memory, or listen while the tab is closed. This is the core blocker for the "Jarvis outside the chat" goal.
2. **Broken AI path**: browser → Anthropic with no key; cannot work locally. No local-model support, no fallback.
3. **Always-on voice impossible**: Web Speech needs a focused tab and a button press; no wake word, TTS quality is OS-default.
4. **Fragile LLM protocol**: relies on the model returning valid JSON; parse failure falls back to stripping braces (`app.js` `API.call`). Small local models need constrained output (Ollama `format: "json"`).
5. **Duplication**: `app.js` and `Rose.jsx` implement the same logic twice → drift risk. Only one should survive.
6. **No memory**: history lives in a JS array, lost on reload; no long-term user context.
7. **No error handling/logging** beyond `console.error`; one generic "I had a hiccup" message.
8. **No security model**: nothing gates powerful actions (there are none yet, but any future tool needs levels + confirmations).
9. **Keyword "router"** (`ONLINE_KEYWORDS`) is naive substring matching.
10. **No tests, manifests, config, or `.env`** — not reproducible on another machine.

## 4. Existing assets outside this folder (important)

A full **daemon rewrite already exists** as `rose-jarvis.zip` (built 2026-10-13 in a Claude cloud session, **not yet unpacked into `Rose/`**). It reuses this UI as a dashboard. Contents / status:

```
config.yaml            all settings (apps map, folders, voice, models, security)
requirements.txt       fastapi uvicorn httpx pydantic pyyaml numpy ddgs pystray pillow sounddevice faster-whisper pytest
start_rose.ps1 / install_autostart.ps1
rose/config.py         defaults + YAML deep-merge
rose/state.py          devices, access level (0 SAFE,1 APPS,2 CODE,3 FULL; FULL auto-expires), event log
rose/permissions.py    destructive-command regexes, L2 allowlist (no chaining/redirects)
rose/brain.py          Ollama (format=json) + Anthropic cloud routing/fallback, tolerant JSON plan parser
rose/fastpath.py       no-LLM regex commands (open/volume/media/time/weather)
rose/core.py           fast-path → brain → permission gate → skills → follow-up pass; code-checked spoken "confirm"
rose/skills/           system.py (apps/url/files/run_command/OpenCode via wsl) web.py media.py home.py
rose/voice/            segmenter (energy VAD), wake (regex on whisper transcript), stt (faster-whisper), tts (SAPI/Piper), listener
rose/tray.py           pystray icon + access-level toggles (ONLY place access can be raised)
rose/server.py         FastAPI dashboard API: 127.0.0.1, per-run token, Host check; HTTP can only LOWER access
rose/main.py           entry: python -m rose.main [--no-voice] [--no-tray] [--open]
ui/                    original index.html/style.css + app.js patched to call /api/* and poll /api/state
tests/test_rose.py     46 tests (all passing in the build sandbox)
```

**Verified (sandbox):** 46 pytest tests, live uvicorn smoke run, headless-Chromium dashboard check (0 JS errors).
**NOT yet verified on the user's PC:** microphone capture, Whisper accuracy, SAPI/Piper speech, tray icon, app launching, WSL/OpenCode hand-off, Ollama round-trip on the i5.

## 5. Target architecture (Phase 2 plan)

User-requested layout; mapping from the zip build in brackets:

```
Rose/
  ROSE_DEV_LOG.md            this file
  config/                    config.yaml (+ .env.example for ANTHROPIC_API_KEY)     [config.yaml, rose/config.py]
  core/                      assistant loop, state, permissions, brain routing       [rose/core.py state.py permissions.py brain.py fastpath.py]
  agents/                    planner/coder agents (OpenCode delegation, multi-step)  [NEW]
  tools/                     skills registry + system/web/media/home                 [rose/skills/]
  memory/                    SQLite long-term memory + FTS5 search                   [NEW]
  voice/                     wake, STT, TTS, listener                                [rose/voice/]
  interface/                 tray.py, server.py, ui/                                 [tray.py server.py ui/]
  tests/  logs/  data/
```

Capability upgrades:
1. **Persistent memory** — SQLite (`data/rose.db`): `facts` (key/value + source + timestamp), `conversations`, `episodes`; FTS5 retrieval of top-k relevant memories injected into the system prompt; explicit "remember/forget" skills; never store secrets/IDs; user can export/wipe. Vector search later (small local embedding model) only if FTS5 proves insufficient.
2. **Robust tools** — keep decorator registry; add schema validation of args, per-tool timeouts, structured results, audit log of every executed action (who/what/level/confirmed).
3. **Resilience** — standard `logging` (rotating file in `logs/`), brain fallback chain (local → cloud → friendly message), skill exceptions contained, health endpoint, Ollama-down detection with clear spoken guidance.
4. **Clean architecture** — separation above; one UI implementation (drop `Rose.jsx` once nothing references it, **after user approval**).
5. **Voice** — optional custom Piper voice trained from the user's recordings (see §7), openWakeWord later to cut CPU.
6. **Agents** — OpenCode hand-off with progress callbacks; later a planner that splits big tasks into small explicit OpenCode tasks.

## 6. Roadmap / status

| # | Item | Status |
|---|---|---|
| P1 | Audit + this log | ✅ done 2026-10-13 |
| P2a | Unpack `rose-jarvis.zip` into `Rose/`, restructure to layout in §5 | ⏳ awaiting user go-ahead |
| P2b | Verify on user's PC: venv (py 3.12), `pytest`, start daemon, mic/TTS/tray | ⏳ |
| P3a | Memory system (SQLite + FTS5) + remember/forget skills + tests | ⏳ |
| P3b | Logging, audit log, health endpoint, `.env.example` | ⏳ |
| P3c | Agents/OpenCode progress + planner | ⏳ |
| P3d | Custom Piper voice integration | ⏳ (needs user recordings + Colab/Kaggle GPU training) |
| P3e | Remove duplicate `Rose.jsx` / dead code (ask first) | ⏳ |
| P3f | openWakeWord upgrade, real device integrations | 💡 later |

## 7. Decisions & constraints (do not re-litigate without the user)

- **Hybrid brain**; cloud optional (needs `ANTHROPIC_API_KEY` env var); tray "Local only" switch.
- **Wake**: phrase "Hey Rose" (whisper-transcript regex) **+** tray icon "Talk now". No hotkey requested.
- **Skills**: apps/files, commands + OpenCode, web search, music/media — all gated by access level; **FULL control toggle** exists, auto-expires (30 min), tray-only.
- **Security invariants (must never regress):** (a) only native tray can raise access above APPS — never the model, never HTTP; (b) destructive commands/out-of-root writes require a spoken "confirm" validated in code; (c) web/file content is untrusted data; (d) dashboard bound to 127.0.0.1 with token + Host check; (e) write_file keeps `.rose.bak` backups.
- **Uncensored**: personal-use local model; no refusal rules added to Rose's own prompt. (Cloud model keeps its own provider policies.)
- **Windows first**: daemon runs in Windows Python 3.12 (needs mic, tray, app launching); OpenCode work happens through `wsl -d archlinux -- bash -lc ...`.
- User's own voice may be cloned; no cloning of others without consent.

## 8. Open questions for the user

1. OK to unpack the daemon build into `Rose/` and restructure to §5 (the 4 prototype files would move into `interface/ui/`; `Rose.jsx` kept until you say delete)?
2. Python 3.12 installed on Windows? (`py -3.12 --version`)
3. Cloud API key available, or stay 100 % local for now?

---

## 9. Changelog (newest first)

### 2026-12-17 — Memory and coding sessions
- **Files:** new `rose/memory.py`, `rose/skills/memory.py`; `rose/core.py`, `rose/fastpath.py`, `rose/brain.py`, `rose/config.py`, `rose/skills/__init__.py`, `tests/test_rose.py`, `README.md`.
- **What changed:** SQLite facts (remember/recall/forget) and session notes ("I'm done" / "Let's work"); facts join the model's instructions; secrets refused.
- **Why:** user wants results faster; memory moved ahead of the rest of step 1 testing.

### 2026-12-17 — Way forward, retry and autostart
- **Decision:** keep Rose and borrow from isair/jarvis, OpenClaw, OpenJarvis or Jarvis-Linux (personal use only; copied code keeps its notice in `THIRD_PARTY.md`). Order: basics → dependable → memory → coding help → proactive → phone → room.
- **Files:** `rose/brain.py`, new `install_autostart.sh`, `tests/test_rose.py`, `README.md`.
- **What changed:** one retry on a Gemini 503; systemd user service starting Rose at login.

### 2026-12-17 — Rose's own music player
- **Files:** new `rose/player.py`; `rose/skills/`, `rose/platform/`, `rose/fastpath.py`, `rose/voice/tts.py`, `rose/voice/listener.py`, `tests/test_rose.py`, `README.md`.
- **What changed:** one mpv process plays songs; new song replaces old; pause/stop/mute; music lowers while Rose speaks; wake word always required during music.
- **Why:** browser autoplay was blocked and songs overlapped in separate tabs. Windows still uses the browser.

### 2026-12-17 — Play the song, not just search
- **Files:** `rose/skills/media.py`, `rose/fastpath.py`, `rose/core.py`, `requirements.txt`, `tests/test_rose.py`, `README.md`.
- **What changed:** `play_music` finds the top result with `yt-dlp` and opens the watch page; "open YouTube and play X" needs no model.
- **Why:** only the search page was opened. Sound also needs Firefox's autoplay permission for youtube.com (user's step).

### 2026-12-17 — Apps are discovered, no lists
- **Files:** new `rose/apps.py`; `rose/platform/`, `rose/brain.py`, `rose/core.py`, `rose/fastpath.py`, `rose/skills/`, `rose/config.py`, `config.yaml`, `config.linux.yaml`, `tests/test_rose.py`, `README.md`.
- **What changed:** `system.apps` and `system.sites` removed. `open_app` searches installed apps (desktop entries / Start Menu), then asks the model for the site's https address, then falls back to a web search.
- **Why:** user wants Rose to recognise apps and websites without being given a list. Windows discovery not yet tested.

### 2026-12-17 — Open websites by name
- **Files:** `config.yaml`, `rose/config.py`, `rose/skills/system.py`, `rose/core.py`, `rose/brain.py`, `rose/fastpath.py`, `tests/test_rose.py`, `README.md`.
- **What changed:** `system.sites` list; unknown names go to the model instead of being refused; "go to X" works.
- **Why:** "open GitHub" was treated as a desktop app and refused.

### 2026-12-17 — Create and open small web apps
- **Files:** `rose/skills/system.py`, `rose/brain.py`, `rose/config.py`, `rose/fastpath.py`, `config.yaml`, `config.linux.yaml`, `tests/test_rose.py`, `README.md`.
- **What changed:** `open_file` skill for HTML inside allowed folders; `system.workspace` for new apps; build requests go to the online brain first.
- **Why:** "make me a calculator and open it" failed because local files could not be opened.

### 2026-12-16 — Free online brain (Gemini)
- **Files:** `rose/brain.py`, `rose/config.py`, `config.linux.yaml`, `start_rose.sh`, `tests/test_rose.py`, `README.md`.
- **What changed:** `brain.cloud.provider` (`anthropic` | `gemini`); Linux uses Gemini's free tier; key read from `~/.config/rose/env`; brain errors are printed to the console.
- **Why:** user wants a free online fallback while Ollama is not yet installed. File contents and command output still stay local. Not yet verified with a real key.

### 2026-12-16 — Stage 1: Rose on Arch Linux
- **Files:** new `rose/platform/`, `config.linux.yaml`, `start_rose.sh`; changed `rose/config.py`, `rose/permissions.py`, `rose/skills/media.py`, `rose/skills/system.py`, `rose/voice/tts.py`, `requirements.txt`, `.gitignore`, `tests/test_rose.py`, `README.md`.
- **What changed:** OS-specific code moved into `rose/platform/`; Piper voice, `playerctl`/`wpctl` media control, bash shell; Linux config overlay; bash backslashes and `echo` globs now need a confirm.
- **Why:** user wants Rose on Arch, Windows and phone. This replaces the "Windows first" decision in §7. Roadmap: Linux → memory and session notes → coding help and music → proactive behaviour → phone → room devices.
- **Verified on Arch:** 90 tests, Piper playback without errors, Whisper on synthesised "Hey Rose", dashboard fast path. **Not yet:** Ollama reply, real microphone, tray menu clicks, Windows after the refactor.

### 2026-12-16 — Safety fixes
- **Files modified:** `rose/core.py`, `rose/permissions.py`, `rose/brain.py`, `rose/state.py`, `rose/skills/system.py`, `rose/skills/__init__.py`, `tests/test_rose.py`, `README.md`.
- **What changed:** confirmation must match a whole phrase; below FULL only clearly read-only commands run unasked (OpenCode always asks, `.git` writes refused); actions planned after reading tool results need a confirm; `open_app` launches only configured apps; file/command output stays off the cloud within a request; HTTP cannot raise the level at all.
- **Why:** review found "ok wait, don't" confirmed destructive actions, CODE level could run arbitrary programs, and web/file text could steer actions.
- **Still open:** earlier replies quoting a file remain in history and can reach the cloud later; confirmation trusts whoever is near the mic; a hand-crafted bare git repo inside Projects could still configure programs for git to run. Windows-only behaviour unverified.

### 2026-10-19 — Dashboard preview + two UI fixes
- **Files modified:** `Rose\ui\app.js`, `Rose\ui\index.html`.
- **What changed:** (1) `UI.addMessage` / `UI.showTyping` now call a new `UI.scrollChatToEnd()` that scrolls `#panel-chat`; previously they scrolled `#messages`, which never overflows. (2) Footer text in `index.html` changed from "Offline AI · Falls back online for real-time info" to "Local AI · cloud only for hard questions".
- **Why:** found while rendering a preview in headless Chromium: after ~5 messages the newest replies were hidden below the fold (bug inherited from the original prototype — wrong scroll container). Footer text was stale after the move to a hybrid brain. Preview used a scripted brain (no Ollama in the sandbox); real UI/server/core code. 46 tests still pass; JS syntax-checked.
- **Also verified:** the `rose-jarvis.zip` the user re-uploaded on 2026-10-19 is byte-identical to the 2026-10-13 build (diff clean).

### 2026-10-13 — Phase 1: audit & log initialisation
- **Files modified:** `C:\Users\andym\Documents\Projects\Rose\ROSE_DEV_LOG.md` (created). **No source files were changed.**
- **What changed:** created this handoff document with environment facts, full audit of the 4 existing files, technical-debt list, description of the separate daemon build, target architecture, roadmap, decisions, open questions.
- **Why:** user required a live, self-contained handoff file before any refactor; audit showed the folder is only a browser prototype, so Phase 2 starts from the daemon rewrite rather than patching the front-end.

### 2026-10-13 (before this folder was audited, separate sandbox) — daemon rewrite built
- **Files:** everything in `rose-jarvis.zip` (see §4) — **not yet in this folder**.
- **What changed:** new Python daemon (brain/skills/permissions/voice/tray/server) + patched dashboard; 46 tests passing in sandbox.
- **Why:** original prototype could not listen outside a browser tab, had no working AI backend, no tools, no memory, no security model; user wants Jarvis-style always-on assistant with toggleable control levels.

### 2026-10-12 — prototype received
- **Files:** `Rose/app.js, index.html, style.css, Rose.jsx` (copied by user, unchanged; sha256 app.js `ef914f0d…`, index.html `47a3fab8…`, style.css `f059c51f…`, Rose.jsx `92a94343…`).
- **Why:** original "main idea" the user wants to make far more powerful.
