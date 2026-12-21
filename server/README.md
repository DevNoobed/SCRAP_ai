# SCRAP Server

The Ubuntu-side service. It runs the agent loop and talks to the local Ollama instance. The Windows desktop is a client only.

## Requirements

- Ubuntu/Linux
- Python 3.11+
- Ollama installed and running
- A model pulled in Ollama, e.g. `ollama pull qwen2.5-coder:1.5b`

## Install

From the repository root:

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `SCRAP_API_TOKEN` to a long random secret. Keep this token private.

Start for a quick test:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Check from another device at `http://192.168.0.147:8000/v1/health`.

## Workspaces

Agent file tools are restricted to `SCRAP_WORKSPACE_ROOT`, defaulting to `server/workspaces`. The desktop sends a workspace name such as `default`, not an arbitrary absolute path. Put project copies inside this folder.

## Security

Do not forward port 8000 to the public internet. Use the shared token on your LAN. The preview has file tools only; terminal execution is intentionally not exposed yet. Back up projects before asking an agent to edit them.
