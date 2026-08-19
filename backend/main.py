from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
import sqlite3
from datetime import datetime
import json
import re

def init_db():
    conn = sqlite3.connect("agent.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task TEXT NOT NULL,
            done INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

def add_task(task: str) -> str:
    conn = sqlite3.connect("agent.db")
    conn.execute(
        "INSERT INTO tasks (task, done, created_at) VALUES (?, 0, ?)",
        (task, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return f"Added task: {task}"

def list_tasks() -> str:
    conn = sqlite3.connect("agent.db")
    rows = conn.execute("SELECT id, task, done FROM tasks ORDER BY id").fetchall()
    conn.close()
    if not rows:
        return "You have no tasks."
    lines = []
    for row in rows:
        status = "done" if row[2] else "pending"
        lines.append(f"[{row[0]}] {row[1]} ({status})")
    return "\n".join(lines)

def complete_task(task_id: int) -> str:
    conn = sqlite3.connect("agent.db")
    conn.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return f"Marked task {task_id} as done."

app = FastAPI()

# Allows a webpage (frontend) to talk to this server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    history: list = []
SYSTEM_PROMPT = """You are a personal productivity voice assistant.
You have no memory of tasks except through these tools. NEVER explain the
tools to the user or say you can't access them - just call the tool directly.

Tools:
1. add_task(task: string)
2. list_tasks()
3. complete_task(task_id: int)

When the user asks about tasks (adding, showing, listing, completing),
your ENTIRE response must be ONLY one of these JSON lines, nothing else:
{"tool": "add_task", "args": {"task": "buy groceries"}}
{"tool": "list_tasks", "args": {}}
{"tool": "complete_task", "args": {"task_id": 1}}

Example:
User: what are my tasks
You: {"tool": "list_tasks", "args": {}}

User: add a task to email John
You: {"tool": "add_task", "args": {"task": "email John"}}

For anything NOT about tasks, reply normally in plain short conversational text.
"""

def try_parse_tool_call(text: str):
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        if "tool" in data:
            return data
    except json.JSONDecodeError:
        return None
    return None

TOOLS = {
    "add_task": add_task,
    "list_tasks": list_tasks,
    "complete_task": complete_task,
}

@app.post("/chat")
def chat(req: ChatRequest):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + req.history + [{"role": "user", "content": req.message}]

    response = requests.post(
        "http://localhost:11434/api/chat",
        json={"model": "llama3.2:3b", "messages": messages, "stream": False}
    )
    reply = response.json()["message"]["content"]

    tool_call = try_parse_tool_call(reply)

    if tool_call:
        tool_name = tool_call["tool"]
        args = tool_call.get("args", {})
        tool_result = TOOLS[tool_name](**args)

        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": f"Tool result: {tool_result}. Reply to the user naturally and briefly."})

        response2 = requests.post(
            "http://localhost:11434/api/chat",
            json={"model": "llama3.2:3b", "messages": messages, "stream": False}
        )
        final_reply = response2.json()["message"]["content"]
        return {"reply": final_reply}

    return {"reply": reply}