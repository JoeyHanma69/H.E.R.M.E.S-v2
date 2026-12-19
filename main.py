r"""
H.E.R.M.E.S - entry point.

Text chat in the terminal, spoken replies (Edge TTS), local LLM via Ollama,
and a set of tools from actions/ the model can call.

Run:   .venv\Scripts\python.exe main.py
       .venv\Scripts\python.exe main.py --mute      (no voice)

Type 'exit' or 'quit' to stop.
"""
from __future__ import annotations

import importlib
import json
import sys
import threading
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
CONFIG_FILE = BASE_DIR / "config" / "api_keys.json"


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
def _installed_models(url: str) -> list[str]:
    try:
        r = requests.get(f"{url}/api/tags", timeout=3)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def load_config() -> dict:
    cfg: dict = {}
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    changed = False
    defaults = {
        "llm_provider": "ollama",
        "llm_url": "http://localhost:11434",
        "tts_engine": "edgetts",
        "tts_voice": "en-GB-RyanNeural",
        "assistant_name": "Hermes",
        "user_name": "Joseph",
    }
    for k, v in defaults.items():
        if k not in cfg:
            cfg[k] = v
            changed = True
    if "llm_model" not in cfg:
        models = _installed_models(cfg["llm_url"])
        preferred = [m for m in models if m.split(":")[0] in ("llama3.2", "llama3.1", "qwen2.5", "qwen3")]
        cfg["llm_model"] = (preferred or models or ["llama3.2"])[0]
        changed = True
    if changed:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(cfg, indent=4), encoding="utf-8")
    return cfg


# --------------------------------------------------------------------------
# Tools: (module, function, description, parameters)
# --------------------------------------------------------------------------
def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}

S = {"type": "string"}

TOOL_SPECS = [
    ("actions.open_app", "open_app",
     "Open an application on the computer by name.",
     _obj({"app_name": S}, ["app_name"])),
    ("actions.web_search", "web_search",
     "Search the web. mode: search | news | research | price.",
     _obj({"query": S, "mode": S}, ["query"])),
    ("actions.weather_report", "weather_action",
     "Show the weather for a city.",
     _obj({"city": S, "time": S}, ["city"])),
    ("actions.computer_settings", "computer_settings",
     "Single OS action: volume_up, volume_down, volume_mute, volume_set, brightness_up, "
     "brightness_down, lock_screen, take_screenshot, minimize_window, maximize_window, "
     "show_desktop, dark_mode, toggle_wifi, etc. 'value' for volume_set.",
     _obj({"action": S, "value": S, "description": S}, ["action"])),
    ("actions.youtube", "youtube_video",
     "YouTube: action play | summarize | get_info | trending. 'query' for what to play.",
     _obj({"action": S, "query": S, "url": S}, ["action"])),
    ("actions.file_controller", "file_controller",
     "Files: action list | create_file | create_folder | move | copy | rename | read | "
     "find | largest | disk_usage. path defaults to desktop.",
     _obj({"action": S, "path": S, "name": S, "content": S, "destination": S, "new_name": S}, ["action"])),
    ("actions.reminder", "reminder",
     "Set a reminder. date YYYY-MM-DD, time HH:MM (24h).",
     _obj({"date": S, "time": S, "message": S}, ["date", "time"])),
    ("actions.system_monitor", "get_system_status",
     "Get CPU, RAM, GPU, disk and temperature status.",
     _obj({})), 
        ("actions.agents", "agents",
     "Specialist agents. agent: email | calendar | research | business | finance | content | "
     "briefing | memory. action: list | draft | add | remember | forget. 'task' is the details.",
     _obj({"agent": S, "action": S, "task": S}, ["agent"])),
]

# Tools that need a yes before running.
CONFIRM = {"file_controller": {"move", "rename", "delete"},
           "computer_settings": {"restart_computer", "shutdown_computer", "toggle_wifi"}, 
                      "agents": {"remember", "forget"},}


class Toolbox:
    def __init__(self):
        self.funcs: dict = {}
        self.decls: list = []
        for mod_name, fn_name, desc, params in TOOL_SPECS:
            try:
                fn = getattr(importlib.import_module(mod_name), fn_name)
            except Exception as e:
                print(f"  [tools] skipped {fn_name}: {type(e).__name__}: {e}")
                continue
            self.funcs[fn_name] = fn
            self.decls.append({"type": "function",
                               "function": {"name": fn_name, "description": desc, "parameters": params}})
        print(f"  [tools] loaded {len(self.funcs)}: {', '.join(self.funcs)}")

    def run(self, name: str, args: dict) -> str:
        fn = self.funcs.get(name)
        if fn is None:
            return f"Unknown tool {name}."
        risky = CONFIRM.get(name, set())
        action = str(args.get("action", "")).lower()
        if action in risky:
            ok = input(f"  Shall I proceed with {name} {action} {args}, sir? [y/N] ").strip().lower()
            if ok != "y":
                return "User declined."
        try:
            if name == "get_system_status":
                return json.dumps(fn(), default=str)
            return str(fn(args) or "Done.")
        except Exception as e:
            return f"{name} failed: {type(e).__name__}: {e}"


# --------------------------------------------------------------------------
# Voice
# --------------------------------------------------------------------------
class Voice:
    def __init__(self, cfg: dict, enabled: bool):
        self.player = None
        if not enabled:
            return
        try:
            from core.tts import create_tts_player
            self.player = create_tts_player(cfg)
        except Exception as e:
            print(f"  [voice] off ({type(e).__name__}: {e})")

    def say(self, text: str) -> None:
        if self.player and text.strip():
            threading.Thread(target=self.player.speak, args=(text,), daemon=True).start()

    def stop(self) -> None:
        if self.player:
            try:
                self.player.stop()
            except Exception:
                pass


# --------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------
def system_prompt(cfg: dict) -> str:
    base = (BASE_DIR / "core" / "prompt.txt").read_text(encoding="utf-8", errors="ignore")
    mem = ""
    try:
        from memory.memory_manager import format_memory_for_prompt, load_memory
        mem = format_memory_for_prompt(load_memory()) or ""
    except Exception:
        pass
    return (f"You are {cfg['assistant_name']}, a personal assistant for {cfg['user_name']}. "
            "You speak as a refined British butler. Keep spoken replies short (1-3 sentences). Only call a tool when the user asks "
            "for an action; otherwise just answer.\n\n" + base + ("\n\n" + mem if mem else ""))


def main() -> None:
    mute = "--mute" in sys.argv
    cfg = load_config()
    from core.llm_client import call_llm, ensure_ollama_running

    name = cfg["assistant_name"].upper()
    print(f"\n=== {name} ===  model: {cfg['llm_model']}  voice: {'off' if mute else cfg['tts_voice']}")
    if not ensure_ollama_running():
        print("Ollama isn't running and couldn't be started. Open Ollama and try again.")
        return

    tools = Toolbox()
    voice = Voice(cfg, enabled=not mute)
    use_tools = True
    history = [{"role": "system", "content": system_prompt(cfg)}]

    import datetime as _dt
    _h = _dt.datetime.now().hour
    _part = "morning" if _h < 12 else "afternoon" if _h < 18 else "evening"
    greeting = f"Good {_part}, sir. {cfg['assistant_name']} at your service. How may I be of assistance?"
    print(f"\n{name}: {greeting}")
    voice.say(greeting)

    while True:
        try:
            user = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user:
            continue
        if user.lower() in ("exit", "quit", "bye"):
            break
        voice.stop()
        history.append({"role": "user", "content": user})

        for _ in range(4):  # allow a few tool round-trips
            try:
                reply = call_llm(history, tools=tools.decls if use_tools else None)
            except RuntimeError as e:
                if use_tools and "400" in str(e):
                    use_tools = False
                    history[0]["content"] += ("\n\nYou have NO tools and NO access to live data "
                        "(CPU, RAM, weather, files, web). Never invent numbers or claim to have done "
                        "an action; say you can't check that right now.")
                    print(f"  [tools] {cfg['llm_model']} doesn't support tool calls - chat only. "
                          "Pull llama3.2 or qwen2.5 in Ollama to enable actions.")
                    continue
                print(f"  [error] {e}")
                reply = {"content": "", "tool_calls": []}
                break

            calls = reply.get("tool_calls") or []
            history.append({"role": "assistant", "content": reply.get("content", ""),
                            **({"tool_calls": calls} if calls else {})})
            if not calls:
                break
            for c in calls:
                fn = c.get("function", {})
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        args = {}
                print(f"  [tool] {fn.get('name')} {args}")
                result = tools.run(fn.get("name", ""), args)
                print(f"  [result] {result[:300]}")
                history.append({"role": "tool", "content": result[:4000]})

        text = (reply.get("content") or "").strip()
        if text:
            print(f"\n{name}: {text}")
            voice.say(text)

        if len(history) > 40:  # keep context small
            history = history[:1] + history[-30:]

    farewell = "Very good, sir. I shall be here should you require me."
    print(f"\n{name}: {farewell}")
    if voice.player:
        voice.player.speak(farewell)


if __name__ == "__main__":
    main()
