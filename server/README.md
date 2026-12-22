# SCRAP Server 0.6.0 (development)

The SCRAP server is a lightweight Ollama gateway. The Rust desktop
application owns the coding-agent loop, project files, tool execution,
approvals, activity events, and diffs.

## Architecture

- **Desktop (Rust/Tauri):** conversations, turns, agent controller, tool
  registry, workspace access, permissions, activity events, and change review.
- **Server (Python/FastAPI):** authenticated requests, Ollama model discovery,
  capability discovery, and transparent Ollama chat proxy.
- **Ollama:** local model inference and native tool-call generation.

The server forwards tool definitions, assistant tool-call messages, tool
results, and streaming responses. It does not execute project tools or
terminal commands. The desktop validates and executes tools, then sends the
result messages back to Ollama.

See [PROTOCOL-0.6.md](PROTOCOL-0.6.md) for the request/response lifecycle.

## Requirements

- Python 3.11+
- Ollama installed and running
- At least one Ollama model

Example model setup:

    ollama pull qwen3:4b

The default model remains configurable; the desktop can select any model
returned by the model discovery endpoint.

## Install

    cd server
    python -m venv .venv

Activate it:

- Linux/macOS: `source .venv/bin/activate`
- Windows PowerShell: `.venv\\Scripts\\Activate.ps1`

Then:

    pip install -r requirements.txt

Copy `.env.example` to `.env` and set a long random `SCRAP_API_TOKEN`.
Start the service:

    uvicorn main:app --host 0.0.0.0 --port 8000

Bind to `0.0.0.0` only if other trusted devices need access. Restrict port
8000 in the host firewall. Keep Ollama bound to localhost. Do not expose this
development server directly to the public internet.

## Configuration

- `OLLAMA_URL`: Ollama API URL (default `http://127.0.0.1:11434`)
- `SCRAP_DEFAULT_MODEL`: fallback model name
- `SCRAP_API_TOKEN`: shared secret for desktop clients

## API

- `GET /v1/health`: server and Ollama status
- `GET /v1/capabilities`: server protocol and supported features
- `GET /v1/models`: installed model names (backwards-compatible response)
- `GET /v1/models/details`: installed model metadata
- `POST /v1/ollama/chat`: authenticated transparent Ollama chat proxy;
  supports native tool calls and NDJSON streaming

Authenticated endpoints accept the `X-SCRAP-Token` header when a token is
configured. If no token is configured, authentication is disabled; set a
strong token before allowing LAN clients to connect.

## Development status

This is the 0.6.0 server foundation, not a production-hardened public service.
The old server-side agent endpoints have been removed from this development
branch: the new desktop owns all coding-agent actions and permissions.
