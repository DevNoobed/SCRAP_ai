import subprocess
from pathlib import Path


class ToolBox:
    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()

    def _safe_path(self, relative):
        target = (self.workspace / relative).resolve()
        if target != self.workspace and self.workspace not in target.parents:
            raise ValueError("That path is outside the selected workspace.")
        return target

    def execute(self, name, args, approve):
        try:
            if name == "list_files":
                folder = self._safe_path(args.get("path", "."))
                if not folder.is_dir():
                    return {"error": "Folder does not exist."}
                entries = []
                for item in sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))[:200]:
                    entries.append({"name": item.name, "type": "file" if item.is_file() else "folder"})
                return {"path": str(folder.relative_to(self.workspace)), "entries": entries}

            if name == "read_file":
                path = self._safe_path(args["path"])
                if not path.is_file():
                    return {"error": "File does not exist."}
                if path.stat().st_size > 300_000:
                    return {"error": "File is larger than the 300 KB read limit."}
                return {"path": args["path"], "content": path.read_text(encoding="utf-8")}

            if name == "write_file":
                path = self._safe_path(args["path"])
                content = args["content"]
                if len(content.encode("utf-8")) > 300_000:
                    return {"error": "File is larger than the 300 KB write limit."}
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
                return {"success": True, "path": args["path"], "bytes": len(content.encode("utf-8"))}

            if name == "run_command":
                command = args["command"].strip()
                if not command:
                    return {"error": "Empty command."}
                if not approve(command):
                    return {"blocked": True, "message": "The user declined this command."}
                result = subprocess.run(command, cwd=self.workspace, shell=True, capture_output=True, text=True, timeout=90)
                return {"return_code": result.returncode, "stdout": result.stdout[-12000:], "stderr": result.stderr[-12000:]}

            return {"error": f"Unknown tool: {name}"}
        except Exception as error:
            return {"error": str(error)}
