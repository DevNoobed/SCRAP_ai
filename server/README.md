# SCRAP Server

Runs the coding agent and local Ollama model. The desktop app is a client.

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com/) installed and running
- A model, for example: `ollama pull qwen2.5-coder:1.5b`

## Install

From the repository root:

```bash
cd server
python -m venv .venv
```

Activate the environment:

- Linux/macOS: `source .venv/bin/activate`
- Windows PowerShell: `.venv\Scripts\Activate.ps1`

Then:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

On Windows, copy `.env.example` to `.env` manually if needed. For another device on a trusted LAN, bind to `0.0.0.0` and connect using the server computer's LAN IP. Do not expose the server directly to the public internet.

## Configuration

Edit `.env`:

- `OLLAMA_URL`: Ollama API URL (default `http://127.0.0.1:11434`)
- `SCRAP_DEFAULT_MODEL`: default model name
- `SCRAP_API_TOKEN`: shared secret; set a long random value before allowing LAN clients
- `SCRAP_WORKSPACE_ROOT`: directory in which SCRAP can create named workspaces

The API token must match the value entered in Desktop > Server settings.

## Workspaces

The desktop sends a workspace name, not an arbitrary absolute path. Projects must be inside `SCRAP_WORKSPACE_ROOT`. File operations are constrained to that root.

## API

- `GET /v1/health`: server and Ollama status
- `GET /v1/models`: installed Ollama models
- `POST /v1/chat`: standard JSON response
- `POST /v1/chat/stream`: server-sent events for planning, file actions, and the final result

