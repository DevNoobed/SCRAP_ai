import json
import requests
from tools import ToolBox

OLLAMA_URL = "http://localhost:11434"


class ScrapAgent:
    def __init__(self, workspace):
        self.workspace = workspace
        self.model = "qwen2.5-coder:1.5b"
        self.history = []
        self.toolbox = ToolBox(workspace)

    def set_workspace(self, workspace):
        self.workspace = workspace
        self.toolbox = ToolBox(workspace)
        self.reset_history()

    def reset_history(self):
        self.history = []

    def list_models(self):
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        response.raise_for_status()
        return [item["name"] for item in response.json().get("models", [])]

    def _tool_specs(self):
        return [
            {"type": "function", "function": {"name": "list_files", "description": "List files and folders inside the selected project workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "Relative folder path, default ."}}, "required": []}}},
            {"type": "function", "function": {"name": "read_file", "description": "Read a text file inside the selected project workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "Relative file path"}}, "required": ["path"]}}},
            {"type": "function", "function": {"name": "write_file", "description": "Create or replace a text file inside the selected project workspace. Always explain what you are changing.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
            {"type": "function", "function": {"name": "run_command", "description": "Run a terminal command in the selected workspace. Use only when needed. The user must approve each command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}
        ]

    def run(self, prompt, activity, approve):
        self.history.append({"role": "user", "content": prompt})
        for _ in range(8):
            response = requests.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": self.model, "messages": self.history, "tools": self._tool_specs(), "stream": False},
                timeout=180
            )
            response.raise_for_status()
            message = response.json().get("message", {})
            calls = message.get("tool_calls", [])
            self.history.append(message)
            if not calls:
                return message.get("content", "The model returned an empty response.")
            for call in calls:
                function = call.get("function", {})
                name = function.get("name", "")
                args = function.get("arguments", {})
                if isinstance(args, str):
                    args = json.loads(args)
                activity(f"Using {name}…")
                result = self.toolbox.execute(name, args, approve)
                self.history.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False)})
        return "I reached the action limit for this task. Review the changes so far, then ask me to continue."

