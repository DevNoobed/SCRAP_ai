# SCRAP

A local-first AI coding agent for Windows, inspired by the focused workflow of Claude Code.

## What this preview includes

- Dark desktop interface with a workspace selector and model picker
- Local Ollama model connection (no paid API key)
- Agent tool loop for listing, reading, and writing project files
- Terminal commands require your approval every time
- File access is restricted to the folder you select
- Windows installer built by GitHub Actions

## Requirements

- Windows 10/11, 64-bit
- [Ollama for Windows](https://ollama.com/download)
- A local model, for example:

```powershell
ollama pull qwen2.5-coder:1.5b
```

For better coding quality, try `qwen2.5-coder:3b` if your PC has enough memory.

## Run from source

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Safety notes

SCRAP can write files inside the selected workspace. It asks before every terminal command, but approved shell commands can still perform destructive actions. Only approve commands you understand and keep backups of important projects. Do not select your whole drive as the workspace.

## Preview limitations

This is an early preview. Conversations are kept in memory only for the current session. There is no automatic project indexing, diff review, undo system, or persistent conversation database yet.
