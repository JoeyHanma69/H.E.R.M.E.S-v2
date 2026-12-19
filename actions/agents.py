"""JARVIS specialist agents. One tool, any role. """  
import csv 
import json 
from datetime import date  
from pathlib import Path 


BASE = Path(__file__).parent.parent 
WORK = BASE / "workspace" 
TASKS = WORK / "tasks.json" 

EMAILS = [  
    {"from": "Sam (demo)", "subject": "Invoice due Friday", "body": "PLease approve invoice 14."}, 
    {"from": "Sam (demo)", "subject": "Lunch?", "body": "Free bext week?"},
] 

EVENTS = [  
    {"start": "10:00", "end": "11:00",  "title": "Project review (demo)"}, 
    {"start": "12:00", "end": "13:00", "title": "Dentist (demo)"},
]  


FORBIDDEN = ["pay", "buy", "sell", "trade", "transfer", "send"] 


def guardian(action: str) -> str | None: 
    if any (action.startswith(word) for word in FORBIDDEN): 
        return "Blocked by Guardian: payments, trades and sending are disabled" 
    return None 

def _load_tasks() -> list:  
    return json.loads(TASKS.read_text(encoding="utf-8")) if TASKS.exists() else [] 

def _draft(role: str, task: str) -> str: 
    from core.llm_client import call_llm_text 
    text = call_llm_text(task, system=f"You are the {role} agent. Be concise. Draft only, never send.") 
    print(f"\n--- {role} draft ---\n{text}\n") 
    return f"The {role} draft is on screen for review." 

def email(action, task): 
    lines = [f"{e['start']}-{e['end']} {e['title']}" for e in EVENTS] 
    ordered = sorted(EVENTS, key=lambda e: e["start"]) 
    for a, b in zip(ordered, ordered[1:]):  
        if b["start"] < a["end"]: 
            lines.append(f"CONFLICT: {a['title']} overlaps {b['title']}") 
    return "DEMO CALENDER\n" + "\n".join(lines)  

def calendar(action, task):
    lines = [f"{e['start']}-{e['end']} {e['title']}" for e in EVENTS]
    ordered = sorted(EVENTS, key=lambda e: e["start"])
    for a, b in zip(ordered, ordered[1:]):
        if b["start"] < a["end"]:
            lines.append(f"CONFLICT: {a['title']} overlaps {b['title']}")
    return "DEMO CALENDAR\n" + "\n".join(lines)

def research(action, task): 
    from actions.web_search import web_search 
    return str(web_search({"query": task, "mode": "research"})) 

def business(action, task): 
    tasks = _load_tasks() 
    if action == "add" and task: 
        tasks.append({"task": task, "added": date.today().isoformat()}) 
        WORK.mkdir(exist_ok=True)  
        TASKS.write_text(json.dumps(tasks, indent=2), encoding="utf-8") 
        return f"Task added: {task}" 
    return "\n".join(t["task"] for t in tasks) or "No tasks recorded." 


def finance(action, task):
    """Totals workspace/expenses.csv (columns: date,category,amount)."""
    path = WORK / "expenses.csv"
    if not path.exists():
        return "No file at workspace/expenses.csv."

    totals, bad, seen = {}, 0, set()
    with path.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                date.fromisoformat(row["date"])
                amount = float(row["amount"])
                category = row["category"]
            except (KeyError, ValueError, TypeError):
                bad += 1
                continue

            key = (row["date"], category, amount)
            if key in seen:
                bad += 1
                continue
            seen.add(key)
            totals[category] = totals.get(category, 0) + amount 
    lines = [f"{c}: {v:.2f}" for c, v in totals.items()]
    lines.append(f"Total: {sum(totals.values()):.2f}. Skipped rows: {bad}")
    return "\n".join(lines) 

def content(action, task): 
    return _draft("content", task) 

def briefing(action, task): 
    return "\n\n".join([email("list", ""), "TASKS\n" + business("list", "")])

def memory(action, task):
    from memory import memory_manager as mm
    if action == "remember" and task:
        return mm.remember(f"fact_{date.today():%Y%m%d}_{abs(hash(task)) % 10000}", task)
    if action == "forget":
        return mm.forget(task)
    notes = mm.load_memory()["notes"]
    return "\n".join(f"{k}: {v['value']}" for k, v in notes.items()) or "Nothing stored."


AGENTS = {f.__name__: f for f in
          (email, calendar, research, business, finance, content, briefing, memory)}


def agents(args: dict) -> str:
    name = str(args.get("agent", "")).lower()
    action = str(args.get("action", "list")).lower()
    blocked = guardian(action)
    if blocked:
        return blocked
    if name not in AGENTS:
        return f"No such agent. Choose from: {', '.join(AGENTS)}."
    return AGENTS[name](action, str(args.get("task", "")))