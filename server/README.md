# SCRAP Server

The server runs Ollama inference and exposes an authenticated model proxy. Project file access and agent tools run in the desktop app on the user's own computer.

## Requirements

- Python 3.11+
- Ollama installed and running
- A coding model, for example: ollama pull qwen2.5-coder:1.5b

## Install

    cd server
    python -m venv .venv

Activate it:

- Linux/macOS: source .venv/bin/activate
- Windows PowerShell: .venv\Scripts\Activate.ps1

Then:

    pip install -r requirements.txt

Copy .env.example to .env and set a long random SCRAP_API_TOKEN. Start the service:

    uvicorn main:app --host 0.0.0.0 --port 8000

Bind to 0.0.0.0 only if other trusted devices need access. Restrict port 8000 in the host firewall. Do not expose this development server directly to the public internet.

## Configuration

- OLLAMA_URL: Ollama API URL (default http://127.0.0.1:11434)
- SCRAP_DEFAULT_MODEL: default model name
- SCRAP_API_TOKEN: shared secret for desktop clients
- SCRAP_WORKSPACE_ROOT: legacy server-side workspace root for the original server agent endpoints

## API

- GET /v1/health: server and Ollama status
- GET /v1/models: installed Ollama models
- POST /v1/ollama/chat: authenticated Ollama chat proxy used by the desktop-local agent
- POST /v1/chat and POST /v1/chat/stream: legacy server-workspace agent endpoints

The desktop-local agent stages project files locally, requests model responses from /v1/ollama/chat, and presents diffs for review before copying changes into the selected project.
