import difflib
import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import requests
from PySide6.QtCore import QThread, Signal


IGNORED = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".idea",
    ".vs", "dist", "build", "target", "bin", "obj", ".scrap-backups"
}
MAX_FILE_BYTES = 500_000


def tool_definitions():
    return [
        {"type": "function", "function": {"name": "list_files", "description": "List project files in the selected local project. Paths are relative.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}}},
        {"type": "function", "function": {"name": "read_file", "description": "Read a text file from the local project. Use a relative path.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
        {"type": "function", "function": {"name": "write_file", "description": "Create or update a file in the local project. Provide complete file contents and a relative path.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
        {"type": "function", "function": {"name": "run_command", "description": "Run a project command such as tests, build, or install dependencies. Every command requires the user's approval. The working directory is the staged project copy.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "reason": {"type": "string"}}, "required": ["command"]}}},
    ]


def safe_path(root: Path, relative: str) -> Path:
    target = (root / relative).resolve()
    if target != root and root not in target.parents:
        raise ValueError("That path is outside the selected project")
    return target


def visible_entries(folder: Path):
    return [p for p in sorted(folder.iterdir(), key=lambda item: (item.is_file(), item.name.lower()))
            if p.name not in IGNORED and not p.name.startswith(".scrap-")]


def project_snapshot(root: Path):
    """Build useful workspace context before asking a small local model to act."""
    files = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root)).lower()):
        relative = path.relative_to(root)
        if any(part in IGNORED or part.startswith(".scrap-") for part in relative.parts):
            continue
        if path.is_file():
            files.append(str(relative).replace("\\", "/"))
        if len(files) >= 300:
            break

    important = []
    preferred = (
        "README.md", "readme.md", "package.json", "pyproject.toml",
        "requirements.txt", "Cargo.toml", "go.mod", "index.html",
        "main.py", "app.py", "vite.config.js", "vite.config.ts"
    )
    for name in preferred:
        path = root / name
        if path.is_file() and path.stat().st_size <= 12000:
            try:
                important.append(f"--- {name} ---\n{path.read_text(encoding='utf-8')[:12000]}")
            except (OSError, UnicodeDecodeError):
                pass
        if sum(len(item) for item in important) >= 24000:
            break

    tree = "\n".join(files) if files else "(No visible files found)"
    docs = "\n\n".join(important) if important else "(No common project overview/config files found)"
    return (
        f"Selected project folder: {root.name}\n"
        f"Absolute local folder: {root}\n"
        f"Visible project file count (up to 300 shown): {len(files)}\n"
        f"Project file tree:\n{tree}\n\n"
        f"Project overview and configuration excerpts:\n{docs}"
    )


class LocalAgentWorker(QThread):
    completed = Signal(dict)
    failed = Signal(str)
    activity = Signal(str)
    approval_requested = Signal(str, object)

    def __init__(self, server_url, token, model, project_path, prompt, history=None, thinking_level="Medium"):
        super().__init__()
        self.server_url = server_url.rstrip("/")
        self.token = token
        self.model = model
        self.project_path = Path(project_path).resolve()
        self.prompt = prompt
        self.history = history or []
        self.thinking_level = thinking_level
        self.allowed_file_reads = False
        self.allowed_file_writes = False

    def request_approval(self, details, permission_type):
        answer = {"choice": "deny"}
        ready = threading.Event()
        self.approval_requested.emit(details, (ready, answer, permission_type))
        ready.wait()
        choice = answer.get("choice", "deny")
        if permission_type == "read" and choice == "always":
            self.allowed_file_reads = True
        if permission_type == "write" and choice == "always":
            self.allowed_file_writes = True
        return choice in ("once", "always")

    def run(self):
        stage = None
        try:
            if not self.project_path.is_dir():
                raise RuntimeError("Choose an existing project folder first.")

            stage = Path(tempfile.mkdtemp(prefix="scrap-project-")) / "workspace"
            shutil.copytree(
                self.project_path, stage,
                ignore=shutil.ignore_patterns(*IGNORED, ".scrap-*"),
                symlinks=True
            )
            self.activity.emit("Created an isolated working copy of your project")

            headers = {"X-SCRAP-Token": self.token} if self.token else {}
            snapshot = project_snapshot(stage)
            messages = [{
                "role": "system",
                "content": (
                    "You are SCRAP, a coding agent working on a COPY of the user's selected local project. "
                    "The user has already selected the project. NEVER ask what project or folder they mean. "
                    "The selected project name, file tree, and important project files are included below. "
                    "For requests like 'read the project', 'what is this project?', or 'explain this codebase', "
                    "inspect the supplied context and use list_files/read_file on relevant source files before answering. "
                    "For coding tasks, inspect the relevant files first and use write_file for real changes. "
                    "Use run_command to test, build, or install dependencies when useful; every command will be "
                    "shown to the user for approval. The current directory is an isolated staged project copy. "
                    "Do not claim a command ran unless its tool result confirms it. Never invent tool results. "
                    "Stay inside the project. Make focused changes, run relevant checks when approved, and "
                    "summarize the result. The user will review all file changes before they are applied. "
                    f"Thinking level: {self.thinking_level}. "
                    "Low means concise planning and focused edits; Medium means inspect dependencies and verify "
                    "the main change; High means broader planning, inspect related files, consider edge cases, "
                    "and run additional checks when approved. Do not pad the response with hidden reasoning.\n\n"
                    + snapshot
                )
            }]
            messages.extend(self.history[-16:])
            messages.append({"role": "user", "content": self.prompt})
            activity = []
            for step in range(16):
                self.activity.emit(f"Thinking with {self.model} · agent step {step + 1}/16")
                response = requests.post(
                    f"{self.server_url}/v1/ollama/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "tools": tool_definitions(),
                        "stream": False,
                        "options": {"temperature": 0.15},
                    },
                    headers=headers,
                    timeout=(10, 600),
                )
                response.raise_for_status()
                message = response.json().get("message", {})
                calls = message.get("tool_calls") or []
                if not calls:
                    reply = message.get("content", "") or "The model returned an empty response."
                    changes = self.collect_changes(stage)
                    self.completed.emit({
                        "reply": reply, "history": messages[1:] + [{"role": "assistant", "content": reply}],
                        "changes": changes, "stage": str(stage),
                        "project": str(self.project_path), "activity": activity,
                    })
                    return

                messages.append(message)
                for call in calls:
                    function = call.get("function") or {}
                    name = function.get("name", "")
                    args = function.get("arguments", {})
                    if isinstance(args, str):
                        args = json.loads(args)
                    if not isinstance(args, dict):
                        result = {"error": "Tool arguments must be an object"}
                    else:
                        label = {
                            "list_files": f"Inspecting {args.get('path', '.')}",
                            "read_file": f"Reading {args.get('path', 'file')}",
                            "write_file": f"Editing {args.get('path', 'file')}",
                            "run_command": f"Requesting approval to run: {args.get('command', 'command')}",
                        }.get(name, f"Unknown tool: {name}")
                        self.activity.emit(label)
                        activity.append(label)
                        result = self.execute_local_tool(stage, name, args)
                    messages.append({
                        "role": "tool", "tool_name": name,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            changes = self.collect_changes(stage)
            self.completed.emit({
                "reply": "I reached the action limit. You can review the work completed so far.",
                "history": messages[1:], "changes": changes, "stage": str(stage),
                "project": str(self.project_path), "activity": activity,
            })
        except Exception as error:
            if stage:
                shutil.rmtree(stage.parent, ignore_errors=True)
            self.failed.emit(str(error))

    def execute_local_tool(self, root, name, args):
        try:
            if name == "list_files":
                folder = safe_path(root, args.get("path", "."))
                if not folder.is_dir():
                    return {"error": "Folder does not exist"}
                return {"path": str(folder.relative_to(root)), "entries": [
                    {"name": p.name, "type": "file" if p.is_file() else "folder"}
                    for p in visible_entries(folder)[:250]
                ]}
            if name == "read_file":
                if not self.allowed_file_reads and not self.request_approval(
                    f"SCRAP wants to read this project file:\n{args['path']}\n\nReading lets the model inspect its contents.",
                    "read"
                ):
                    return {"approved": False, "message": "The user denied file access. Do not retry."}
                path = safe_path(root, args["path"])
                if not path.is_file():
                    return {"error": "File does not exist"}
                if path.stat().st_size > MAX_FILE_BYTES:
                    return {"error": "File exceeds the 500 KB read limit"}
                return {"path": args["path"], "content": path.read_text(encoding="utf-8")}
            if name == "write_file":
                if not self.allowed_file_writes and not self.request_approval(
                    f"SCRAP wants permission to edit this project file:\n{args['path']}\n\nEdits are made in a temporary copy and shown for review before applying.",
                    "write"
                ):
                    return {"approved": False, "message": "The user denied file editing. Do not retry."}
                path = safe_path(root, args["path"])
                content = args["content"]
                if len(content.encode("utf-8")) > MAX_FILE_BYTES:
                    return {"error": "File exceeds the 500 KB write limit"}
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                return {"success": True, "path": args["path"]}
            if name == "run_command":
                command = args["command"]
                if not isinstance(command, str) or not command.strip():
                    return {"error": "Command is empty"}
                if not self.request_approval(
                    f"{args.get('reason') or 'SCRAP wants to run a command.'}\n\n{command}",
                    "command"
                ):
                    return {"approved": False, "message": "The user denied this command. Do not retry it."}
                completed = subprocess.run(
                    command, cwd=root, shell=True, capture_output=True,
                    text=True, errors="replace", timeout=180
                )
                return {
                    "approved": True, "returncode": completed.returncode,
                    "stdout": completed.stdout[-12000:],
                    "stderr": completed.stderr[-12000:],
                }
            return {"error": f"Unknown tool: {name}"}
        except subprocess.TimeoutExpired:
            return {"error": "Command timed out after 180 seconds"}
        except Exception as error:
            return {"error": str(error)}

    def collect_changes(self, stage):
        changes = []
        for staged_file in stage.rglob("*"):
            if not staged_file.is_file() or staged_file.is_symlink() or any(
                part in IGNORED for part in staged_file.relative_to(stage).parts
            ):
                continue
            relative = staged_file.relative_to(stage)
            original = self.project_path / relative
            try:
                new_text = staged_file.read_text(encoding="utf-8")
                old_text = original.read_text(encoding="utf-8") if original.is_file() else ""
                if old_text == new_text:
                    continue
                diff = "".join(difflib.unified_diff(
                    old_text.splitlines(True), new_text.splitlines(True),
                    fromfile=f"original/{relative}", tofile=f"proposed/{relative}"
                ))
                if not diff:
                    diff = f"New or binary file: {relative}"
                changes.append({"path": str(relative), "diff": diff, "staged": str(staged_file)})
            except (UnicodeDecodeError, OSError):
                changes.append({"path": str(relative), "diff": f"Binary or unreadable file: {relative}", "staged": str(staged_file)})
        return changes
