import json
import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

APP_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(os.getenv("SCRAP_WORKSPACE_ROOT", str(APP_DIR / "workspaces"))).expanduser().resolve()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("SCRAP_DEFAULT_MODEL", "qwen2.5-coder:1.5b")
API_TOKEN = os.getenv("SCRAP_API_TOKEN", "").strip()

app = FastAPI(title="SCRAP Server", version="0.6.0-dev")

from v06_api import router as v06_router

app.include_router(v06_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    model: str | None = None
    workspace: str = "default"
    history: list[dict[str, Any]] = Field(default_factory=list)


def authorize(token: str | None):
    if API_TOKEN and token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid SCRAP server token")


def workspace_path(name: str) -> Path:
    candidate = (WORKSPACE_ROOT / name).resolve()
    if candidate != WORKSPACE_ROOT and WORKSPACE_ROOT not in candidate.parents:
        raise HTTPException(status_code=400, detail="Workspace path is outside the configured workspace root")
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def tool_specs():
    return [
        {"type": "function", "function": {"name": "list_files", "description": "Inspect the project structure before making changes. Paths must be relative to the selected workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}}},
        {"type": "function", "function": {"name": "read_file", "description": "Read the complete contents of an existing project file before editing it. Use a relative path.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
        {"type": "function", "function": {"name": "write_file", "description": "Actually create or update a project file. You must provide the complete new file contents and a relative path. Never describe a write instead of calling this tool.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    ]


def safe_file(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if target != root and root not in target.parents:
        raise ValueError("Path escapes the selected workspace")
    return target


def execute_tool(root: Path, name: str, args: dict[str, Any]):
    try:
        if name == "list_files":
            folder = safe_file(root, args.get("path", "."))
            if not folder.is_dir():
                return {"error": "Folder does not exist"}
            entries = []
            for item in sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))[:250]:
                entries.append({"name": item.name, "type": "file" if item.is_file() else "folder"})
            return {"path": str(folder.relative_to(root)), "entries": entries}

        if name == "read_file":
            path = safe_file(root, args["path"])
            if not path.is_file():
                return {"error": "File does not exist"}
            if path.stat().st_size > 300_000:
                return {"error": "File exceeds the 300 KB read limit"}
            return {"path": args["path"], "content": path.read_text(encoding="utf-8")}

        if name == "write_file":
            path = safe_file(root, args["path"])
            content = args["content"]
            if len(content.encode("utf-8")) > 300_000:
                return {"error": "File exceeds the 300 KB write limit"}
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return {"success": True, "path": args["path"], "bytes": len(content.encode("utf-8"))}

        return {"error": f"Unknown tool: {name}"}
    except Exception as error:
        return {"error": str(error)}


@app.on_event("startup")
def prepare_workspaces():
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)


@app.get("/v1/health")
def health():
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        response.raise_for_status()
        return {"status": "online", "ollama": "connected", "models": len(response.json().get("models", []))}
    except requests.RequestException:
        return {"status": "online", "ollama": "offline", "models": 0}


@app.get("/v1/models")
def models(x_scrap_token: str | None = Header(default=None)):
    authorize(x_scrap_token)
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
        response.raise_for_status()
        return {"models": [item["name"] for item in response.json().get("models", [])], "default": DEFAULT_MODEL}
    except requests.RequestException as error:
        raise HTTPException(status_code=503, detail=f"Cannot reach Ollama: {error}")


def run_agent(request: ChatRequest):
    root = workspace_path(request.workspace)
    model = request.model or DEFAULT_MODEL
    messages = [{
        "role": "system",
        "content": (
            "You are SCRAP, an autonomous coding agent. Make real changes inside the selected workspace. "
            "For coding tasks, inspect files first with list_files and read_file, then make changes with write_file. "
            "Use relative paths only and stay inside the workspace. Never claim a write succeeded unless the tool did. "
            "Use native tool calls only. If a key requirement is unclear, ask one focused question. "
            "After completing the work, summarize changes and affected paths."
        )
    }]
    messages.extend(request.history[-18:])
    messages.append({"role": "user", "content": request.prompt})
    activity = []
    changes = []
    yield {"type": "activity", "message": "Planning task and preparing workspace"}

    for _ in range(10):
        try:
            response = requests.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "tools": tool_specs(),
                    "stream": False,
                    "options": {"temperature": 0.15},
                },
                timeout=300,
            )
            response.raise_for_status()
        except requests.RequestException as error:
            yield {"type": "error", "message": f"Ollama request failed: {error}"}
            return

        message = response.json().get("message", {})
        calls = message.get("tool_calls") or []
        if not calls:
            content = message.get("content", "")
            try:
                parsed = json.loads(content) if isinstance(content, str) else None
            except (TypeError, ValueError):
                parsed = None
            if isinstance(parsed, dict) and ("name" in parsed or "arguments" in parsed):
                content = "I couldn't turn the model response into a real file action. Please retry."
            messages.append({"role": "assistant", "content": content})
            yield {"type": "result", "data": {
                "reply": content or "I didn't get a usable response.",
                "history": messages[1:], "activity": activity,
                "changes": changes, "model": model,
            }}
            return

        messages.append(message)
        valid_names = {"list_files", "read_file", "write_file"}
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name", "")
            args = function.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except (TypeError, ValueError):
                    args = None
            if name not in valid_names or not isinstance(args, dict):
                messages.pop()
                yield {"type": "result", "data": {
                    "reply": "The model attempted an invalid action. SCRAP stopped safely.",
                    "history": messages[1:], "activity": activity,
                    "changes": changes, "model": model,
                }}
                return
            if name in {"read_file", "write_file"} and not isinstance(args.get("path"), str):
                messages.pop()
                yield {"type": "result", "data": {
                    "reply": "The model attempted a file action without a valid relative path.",
                    "history": messages[1:], "activity": activity,
                    "changes": changes, "model": model,
                }}
                return
            if name == "write_file" and not isinstance(args.get("content"), str):
                messages.pop()
                yield {"type": "result", "data": {
                    "reply": "The model attempted a write without file contents. No file was changed.",
                    "history": messages[1:], "activity": activity,
                    "changes": changes, "model": model,
                }}
                return

            label = {
                "list_files": f"Inspecting {args.get('path', '.')}",
                "read_file": f"Reading {args.get('path', 'file')}",
                "write_file": f"Building {args.get('path', 'file')}",
            }[name]
            activity.append(label)
            yield {"type": "activity", "message": label}
            result = execute_tool(root, name, args)
            messages.append({
                "role": "tool", "tool_name": name,
                "content": json.dumps(result, ensure_ascii=False),
            })
            if name == "write_file" and result.get("success"):
                changes.append(args["path"])
                label = f"Updated {args['path']}"
                activity.append(label)
                yield {"type": "activity", "message": label}

    yield {"type": "result", "data": {
        "reply": "I reached the action limit. Review the files changed so far and ask me to continue.",
        "history": messages[1:], "activity": activity,
        "changes": changes, "model": model,
    }}


@app.post("/v1/ollama/chat")
def ollama_chat(payload: dict[str, Any], x_scrap_token: str | None = Header(default=None)):
    """Authenticated Ollama proxy. Project tools execute locally in the desktop app."""
    authorize(x_scrap_token)
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=(10, 600),
            stream=bool(payload.get("stream")),
        )
        response.raise_for_status()
        if payload.get("stream"):
            def chunks():
                try:
                    for line in response.iter_lines():
                        if line:
                            yield line + b"\n"
                finally:
                    response.close()
            return StreamingResponse(
                chunks(),
                media_type="application/x-ndjson",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        return response.json()
    except requests.RequestException as error:
        raise HTTPException(status_code=503, detail=f"Cannot reach Ollama: {error}")


@app.post("/v1/chat")
def chat(request: ChatRequest, x_scrap_token: str | None = Header(default=None)):
    authorize(x_scrap_token)
    final = None
    for event in run_agent(request):
        if event["type"] == "error":
            raise HTTPException(status_code=503, detail=event["message"])
        if event["type"] == "result":
            final = event["data"]
    return final or {"reply": "The agent ended without a result.", "history": [], "activity": [], "changes": []}


@app.post("/v1/chat/stream")
def chat_stream(request: ChatRequest, x_scrap_token: str | None = Header(default=None)):
    authorize(x_scrap_token)

    def events():
        for event in run_agent(request):
            yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })
