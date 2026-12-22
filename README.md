# SCRAP

A local-first AI coding agent. SCRAP Desktop works on project folders on your own PC. The AI model runs through an Ollama server you control. No paid API keys or SCRAP-hosted account are required.

> **SCRAP 0.6.0 is being rebuilt.** The new Tauri 2 + Rust + TypeScript desktop application is under `desktop/`. It is an early development shell, not a replacement for the stable 0.5.x app yet. See [desktop setup](desktop/README.md) and the [0.6.0 architecture](desktop/ARCHITECTURE.md).

## Stable 0.5.x application

The existing Python/PySide6 desktop app and FastAPI server remain available on this branch as the stable 0.5.x implementation while the 0.6.0 rebuild is developed separately.

## How the 0.5.x app works

- Desktop PC: opens your project folder, creates a temporary working copy, runs approved project commands, and shows a diff review.
- AI server: runs Ollama and provides model responses. It does not need access to your project files.
- Review: SCRAP does not copy staged file edits into your original project until you choose Apply changes.

## 0.5.x quick start

### 1. Set up the AI server

Requirements: Linux, macOS, or Windows, Python 3.11+, and Ollama.

Install Ollama and pull a coding model:

    ollama pull qwen2.5-coder:1.5b

Clone the repository and install the server:

    git clone https://github.com/DevNoobed/SCRAP_ai.git
    cd SCRAP_ai/server
    python -m venv .venv

Activate the environment:

- Linux/macOS: source .venv/bin/activate
- Windows PowerShell: .venv\\Scripts\\Activate.ps1

Then install and start:

    pip install -r requirements.txt

Copy .env.example to .env, set a long random SCRAP_API_TOKEN, and start:

    uvicorn main:app --host 0.0.0.0 --port 8000

Use 0.0.0.0 only when other devices on your trusted private network need to connect. Restrict port 8000 in your firewall. Do not expose this development server directly to the public internet.

### 2. Install SCRAP Desktop

Download the latest SCRAP-Setup installer from GitHub Releases.

To run the 0.5.x app from source:

    pip install -r requirements.txt
    python app.py

## 0.6.0 development

See [desktop/README.md](desktop/README.md) for Tauri development requirements and commands. The new desktop currently contains the interface foundation and native project-folder selection; its Ollama agent, persistent conversations, workspace tools and verification system are still being built.

## Privacy and security

- Project files are intended to be read and staged locally by the desktop app. The model server receives prompts and file contents needed for the task.
- Keep the server API token private.
- Keep the AI server on a trusted network and restrict inbound access with your firewall.
- Back up important projects. Review diffs before applying.
- Terminal approvals are not a full operating-system sandbox.
