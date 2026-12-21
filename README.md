# SCRAP

**A local-first AI coding agent.** The desktop app connects to a server you run yourself. The server uses [Ollama](https://ollama.com/) to run open-weight models locally. No paid API key or SCRAP-hosted account is required.

## Quick start

### 1. Set up the AI server

Requirements: Linux, macOS, or Windows, Python 3.11+, and [Ollama](https://ollama.com/download).

Install Ollama, then pull a coding model:

```bash
ollama pull qwen2.5-coder:1.5b
```

Clone this repository and install the server:

```bash
git clone https://github.com/DevNoobed/SCRAP_ai.git
cd SCRAP_ai/server
python -m venv .venv
```

Activate the environment:

- Linux/macOS: `source .venv/bin/activate`
- Windows PowerShell: `.venv\Scripts\Activate.ps1`

Then install and start:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

On Windows, copy `.env.example` to `.env` manually if `cp` is unavailable. Open `http://127.0.0.1:8000/v1/health` to check the server.

### 2. Install the desktop app

Download the latest **SCRAP-Setup-*.exe** from [GitHub Releases](https://github.com/DevNoobed/SCRAP_ai/releases). Python and Ollama are only needed on the computer running the AI server.

To run the desktop app from source:

```bash
pip install -r requirements.txt
python app.py
```

### 3. Connect the desktop app

1. Open SCRAP Desktop and choose **Server settings**.
2. On the same computer, use `http://localhost:8000`.
3. If the server is on another computer on your private network, use `http://SERVER-LAN-IP:8000` and start the server with `--host 0.0.0.0`.
4. Enter the matching access token if you configured one.
5. Choose a workspace name and describe your task.

## Projects and workspaces

The server can only access folders inside its configured workspace root. By default, projects live in `server/workspaces`. Put a project folder there and enter its folder name in SCRAP's Workspace field. SCRAP does not currently browse arbitrary folders on the desktop PC.

## Models

The default model is `qwen2.5-coder:1.5b`. It is small enough for modest hardware, but may struggle with complex tasks. Larger coding models can perform better and require more RAM. Pull another model through Ollama and select its exact name in SCRAP.

## Privacy and security

- Inference and project files stay on the computer running Ollama and the SCRAP server.
- The desktop checks GitHub Releases for app updates.
- Set a long random `SCRAP_API_TOKEN` before allowing other devices to connect.
- Keep the server on a trusted private network. Do not port-forward it or expose it directly to the public internet.
- Back up important projects before letting an AI agent edit them.

## Current limitations

This is an early preview. SCRAP can list, read, and write files in its server workspace, and the desktop displays live planning/tool activity. Terminal execution, approval prompts, diff review/rollback, and MCP integrations are not implemented yet.
