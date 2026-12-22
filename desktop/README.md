# SCRAP Desktop 0.6.0

The new SCRAP desktop application is being rebuilt with Tauri 2, Rust, TypeScript and CSS.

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

## Current milestone

This is the first desktop-shell milestone. It includes the sketch-based interface, in-memory chat navigation, model selector presentation and native project-folder selection.

The Ollama connection, persistent conversations, coding-agent loop, project tools, permissions and verification engine are not connected yet. They will be implemented in subsequent milestones.