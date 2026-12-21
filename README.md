# SCRAP

A local-first AI coding agent. SCRAP Desktop works on project folders on your own PC. The AI model runs through an Ollama server you control. No paid API keys or SCRAP-hosted account are required.

## How it works

- Desktop PC: opens your project folder, creates a temporary working copy, runs approved project commands, and shows a diff review.
- AI server: runs Ollama and provides model responses. It does not need access to your project files.
- Review: SCRAP does not copy staged file edits into your original project until you choose Apply changes.

## Quick start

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
- Windows PowerShell: .venv\Scripts\Activate.ps1

Then install and start:

    pip install -r requirements.txt

Copy .env.example to .env, set a long random SCRAP_API_TOKEN, and start:

    uvicorn main:app --host 0.0.0.0 --port 8000

Use 0.0.0.0 only when other devices on your trusted private network need to connect. Restrict port 8000 in your firewall. Do not expose this development server directly to the public internet.

### 2. Install SCRAP Desktop

Download the latest SCRAP-Setup installer from GitHub Releases.

To run from source:

    pip install -r requirements.txt
    python app.py

### 3. Connect and choose a project

1. Open SCRAP Desktop.
2. Open Server settings and enter your AI server address (same PC: http://localhost:8000; another computer: http://SERVER-LAN-IP:8000).
3. Enter the same SCRAP_API_TOKEN configured on the server.
4. Use the model picker beside Send to choose any model installed in Ollama.
5. Choose Chat for normal questions and conversations. Chat mode does not need a project folder.
6. Choose Code, select a project folder, and describe what you want SCRAP to inspect, build, or change.

## Chat, Code, and conversation history

- Chat mode is a normal assistant conversation. It does not access local project files.
- Code mode uses the selected local project, project-aware context, file tools, and approved terminal commands.
- Conversation history is stored locally in the desktop app's application-data folder. Chat and Code keep separate model context within each conversation.
- The model picker shows the models currently installed on the connected Ollama server. To add one, run `ollama pull MODEL_NAME` on that server, then reconnect or restart SCRAP.

## Review and command approvals

SCRAP works on a temporary copy of the selected project. When it finishes, the diff review shows proposed file changes. Choose Apply changes to copy them into the original folder, or Discard to leave the original project unchanged.

If SCRAP wants to run a terminal command (for example, tests or a build), it asks first. Read the command before approving it. Approved shell commands run with your Windows account's permissions. A working directory inside the temporary project copy does not sandbox commands from accessing other files or resources.

Large dependency and generated folders such as .git, node_modules, .venv, dist, and build are excluded from the temporary copy.

## Models

The default model is qwen2.5-coder:1.5b. It is small enough for modest hardware, but may struggle with complex tasks or tool calling. Larger coding models can perform better and require more RAM.

## Privacy and security

- Project files are read and staged locally by the desktop app. The model server receives prompts and file contents needed for the task.
- Keep the server API token private.
- Keep the AI server on a trusted network and restrict inbound access with your firewall.
- Back up important projects. Review diffs before applying.
- Terminal approvals are not a full operating-system sandbox.

## Current limitations

This is an early preview. Review currently supports proposed file changes that SCRAP creates or updates; file deletion and per-hunk selection are not supported. Command approval is per command. MCP integrations and rollback after applying changes are not implemented yet.
