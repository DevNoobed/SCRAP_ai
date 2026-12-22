# SCRAP

A free, open-source, local-first AI coding agent. SCRAP Desktop works on a project folder on your PC. The model runs through an Ollama server you control. No paid API key or SCRAP-hosted account is required.

## SCRAP 0.6.0

The 0.6.0 desktop app is built with Tauri 2, Rust and TypeScript.

- Connects to a SCRAP Server and discovers installed Ollama models.
- Runs a desktop-owned agent loop using Ollama's native tool-call protocol.
- Provides workspace-scoped `list_files`, `read_file`, and `write_file` tools.
- Provides a restricted `run_command` tool for supported build and test commands.
- Shows real agent steps and tool results in the conversation.
- Keeps project file access and command execution on the desktop PC.

The agent is an early 0.6.0 release: conversations are currently in memory, file edits are written directly to the selected workspace, and terminal execution is restricted to a small allowlist. It is not a full OS sandbox or a replacement for reviewing your changes.

## Architecture

- **Desktop:** opens the workspace, runs the agent loop, validates tool names and paths, executes project tools and displays activity.
- **SCRAP Server:** authenticates clients, lists Ollama models, reports capabilities and forwards chat/tool-call messages.
- **Ollama:** runs the model on hardware you control.

The server does not receive direct access to your project folder and does not execute project commands.

## Server setup

Requirements: Python 3.11+, Ollama and at least one installed model.

Pull a model, for example:

    ollama pull qwen3:4b

Install the server:

    git clone https://github.com/DevNoobed/SCRAP_ai.git
    cd SCRAP_ai/server
    python -m venv .venv

Activate the environment:

- Linux/macOS: `source .venv/bin/activate`
- Windows PowerShell: `.venv\\Scripts\\Activate.ps1`

Then:

    pip install -r requirements.txt

Copy `.env.example` to `.env`, set a long random `SCRAP_API_TOKEN`, and start:

    uvicorn main:app --host 0.0.0.0 --port 8000

Use `0.0.0.0` only when other trusted devices on your private network need to connect. Restrict port 8000 in your firewall. Do not expose this server directly to the public internet.

## Desktop setup

Download the Windows installer from [GitHub Releases](https://github.com/DevNoobed/SCRAP_ai/releases).

To build from source, install Rust stable, Node.js 20+ and the Tauri 2 platform prerequisites. Then:

    cd desktop
    npm install
    npm run tauri dev

## Safety notes

- The agent can read and write files inside the selected project folder.
- `run_command` accepts only supported build/test/status commands; arbitrary shell commands are blocked.
- File edits are direct in this release. Back up important work and inspect changes in your editor or version control.
- The model receives prompts and the file contents needed for the task.
- Keep your server token private and restrict server access to trusted devices.
