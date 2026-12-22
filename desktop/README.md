# SCRAP Desktop 0.6.0

The SCRAP desktop application uses Tauri 2, Rust and TypeScript. It connects to a SCRAP Server that proxies requests to Ollama.

## Requirements

- Rust stable and Cargo
- Node.js 20+
- npm
- Tauri 2 platform prerequisites: https://v2.tauri.app/start/prerequisites/

## Development

From this directory:

```bash
npm install
npm run tauri dev
```

Build a production bundle:

```bash
npm run tauri build
```

## Included in 0.6.0

- Dark chat interface with project selection and multiple in-memory chats.
- Server URL and optional API-token settings.
- Installed Ollama model discovery and model selection.
- Rust-owned agent loop using native Ollama tool calls.
- Workspace tools: `list_files`, `read_file`, and `write_file`.
- Restricted `run_command` for selected build, test and Git status commands.
- Live activity events displayed in the chat.

## Current limitations

- Chat history is not persisted between app restarts.
- File writes are applied directly; a visual diff/approval workflow is not included yet.
- Terminal commands are intentionally allowlisted; arbitrary shell execution is not supported.
- Tool support depends on the selected Ollama model correctly producing native tool calls.
- The command allowlist is intentionally small and may need expanding for individual languages and frameworks.
