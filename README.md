# ROSE — your Jarvis

Rose now runs **in the background of my  PC**, not inside a browser tab.

- Say **"Hey Rose, open VS Code"** from anywhere in the room. Rose answers out loud.
- After she speaks you have ~8 s to answer **without** repeating the wake phrase (normal conversation).
- Tray icon (bottom-right, near the clock) shows what she's doing and holds the **access toggles**.
- The old chat UI is now her **dashboard** (http://localhost:8765) and mirrors everything you say to her.
- Brain: **local Ollama** by default (private, uncensored model); the **cloud model** only steps in for long/hard requests or if Ollama is down.

---

## Arch Linux

```bash
sudo pacman -S ollama portaudio playerctl python-gobject libappindicator
sudo systemctl enable --now ollama
ollama pull huihui_ai/qwen2.5-abliterate:3b

./start_rose.sh --help            # first run creates .venv and installs requirements
.venv/bin/python -m piper.download_voices en_US-amy-medium --data-dir data/voices
./start_rose.sh --open            # add --no-voice to type instead of talk
```

**Free online brain (Gemini).** Create a key at https://aistudio.google.com, then store it outside the project:

```bash
mkdir -p ~/.config/rose
read -rsp "Gemini key: " k && printf 'GEMINI_API_KEY=%s\n' "$k" > ~/.config/rose/env && chmod 600 ~/.config/rose/env
```

Rose uses it when Ollama fails, and first for long or "hard" requests. On the free tier Google may use what is sent to improve its products; tray → **Local only** turns it off.

**Opening things.** Say "open LibreOffice" or "open YouTube". Rose looks for an installed app first (your app menu; on Windows the Start Menu), otherwise opens the website, and if she can't tell which site you mean, a web search. There is no list to maintain.

**Music.** Say "play Last Last by Burna Boy" or "open YouTube and play …". Rose plays the top result in her own mpv window (`sudo pacman -S mpv`): a new song replaces the old one, and "pause" and "stop" control it. While a song plays, say "Hey Rose" before each command. Without mpv the video opens in the browser. If lookups start failing, run `.venv/bin/pip install -U yt-dlp`.

**Make small apps.** Raise access to CODE in the tray, then ask "make me a calculator and open it". Rose writes it under `~/Projects/RoseApps` and opens it in your browser.

**Memory.** "Remember that …", "what do you remember?", "forget …". When you stop, say "I'm done, next I need to …"; later "Let's work" (or "let's work on IAI") opens the project in VS Code and reads the note back. It is stored in `data/rose.db` on this computer. Saved facts are sent to the online model when it answers; session notes are not.

**Start at login.** `./install_autostart.sh` sets Rose up as a systemd user service. Logs: `journalctl --user -u rose -f`. Stop for now: `systemctl --user stop rose`. Turn off: `systemctl --user disable rose`. Stop it before running `./start_rose.sh` by hand, since both use port 8765.

Linux settings are in `config.linux.yaml`, applied on top of `config.yaml`. The tray menu needs a bar with a tray (waybar's `tray` module).
The rest of this page describes the Windows install.

## 1. Install (Windows PowerShell, NOT WSL)

Use **Python 3.12** (3.14 breaks the audio/AI dependencies you hit before). Check with `py -3.12 --version`.

```powershell
cd C:\Users\andym\Documents\Projects\rose-jarvis // open the folder part where ur rose folder is located before proceeding with the next commands
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. Check Ollama has your model

```powershell
ollama list
```

Copy the exact model name into `config.yaml` → `brain.local.model`
(default there: `qwen2.5-3b-abliterated:latest`). Rose asks the model for plain JSON, so it does **not** need tool-calling support.

## 3. (Optional) turn on the cloud brain for hard questions

```powershell
setx ANTHROPIC_API_KEY "sk-ant-your-key"
```

Open a **new** PowerShell afterwards. No key = Rose stays 100 % local. Tray → **Local only** forces that at any time.

## 4. Run the tests (no mic needed)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: `131 passed`.

## 5. Start Rose

```powershell
.\start_rose.ps1 --open
```

First start downloads the speech model (~150 MB) — wait for `listening — say "Hey Rose"` in the console.
A coloured orb appears in the tray. Try, in this order:

1. Say: **"Hey Rose, what time is it?"** (instant, no AI needed)
2. Say: **"Hey Rose, open VS Code."**
3. Say: **"Hey Rose, tell me a joke."** (goes through Ollama — expect a few seconds on your i5)

Mic too jumpy or deaf? Edit `voice.min_rms` in `config.yaml` (lower = more sensitive).
French speaker? Set `stt_model: base` and `stt_language: fr` (or `null` for auto).

## 6. Start with Windows

```powershell
.\install_autostart.ps1
```

---

## Access levels — the toggle you asked for

Right-click the tray icon → **Access level**:

| Level | Name | Rose can… |
|---|---|---|
| 0 | SAFE | chat, weather, web search, time, volume/media keys, bedroom devices |
| **1** | **APPS** *(default)* | + open installed apps and websites, search & read files **inside your Projects folder** |
| 2 | CODE | + write files in Projects (auto `.bak` backup, not inside `.git`), run allow-listed commands (read-only ones such as `git status` or `ls` run straight away; `pytest`, `git commit` and anything reaching outside your folders ask first), **hand coding tasks to OpenCode** after you confirm (runs in WSL, tells you when finished) |
| 3 | FULL | + any command, any file anywhere. **Auto-expires after 30 min** (`security.full_control_minutes`). Tray icon turns red. |

Safety rules that hold at **every** level, including FULL:

- **Only you can raise access** — from the tray. Not the model, not a web page, not the dashboard (HTTP can only lower it).
- **Destructive actions need a spoken "confirm"** (deleting, `git reset --hard`, force-push, shutdown, registry edits, writing outside your Projects folder…). The "yes" is checked by code, not by the AI: the whole reply must be "confirm", "yes", "do it", "go ahead" or "proceed" ("ok" and "sure" don't count).
- Web/file content is treated as untrusted data. After Rose has read any, further actions in that request ask you first (except time, devices, media keys and reading inside your folders).
- Within one request, file contents and command output are never sent to the cloud brain.
- The dashboard only answers on `127.0.0.1` with a per-run token and a Host check (blocks other websites from driving Rose).

## What's where

```
config.yaml            all settings (folders, voice, models)
rose/brain.py          local Ollama + cloud routing, JSON plan parsing
rose/core.py           fast-path → brain → permission gate → skills → confirmation
rose/skills/           system.py (apps/files/commands/OpenCode) web.py media.py home.py
rose/voice/            wake phrase, mic segmenter, faster-whisper STT, SAPI/Piper TTS
rose/tray.py           tray icon + access toggles
rose/server.py         dashboard API (token-guarded)
ui/                    your original UI, now wired to the daemon
```

Add a skill = one decorated function in `rose/skills/` (look at `media.py`; ~15 lines).

## Honest status

- **Tested (91 automated tests; the real server run and headless-browser dashboard check predate the safety fixes):** brain parsing and routing, permission levels, confirmation flow, destructive-command detection, file scoping, server auth/rebinding protection, speech segmentation on synthetic audio, wake-phrase matching.
- **Not testable in my cloud sandbox, so first-run on your PC is the real test:** microphone capture, Whisper accuracy on your voice/room, Windows speech output, the tray icon, launching apps, WSL/OpenCode hand-off. If one misbehaves, send me the console output and I'll fix it.
- "Hey Rose" is detected by transcribing speech (works with any phrase, no training, but uses some CPU while people talk). A trained openWakeWord model would be lighter — a good later upgrade.
