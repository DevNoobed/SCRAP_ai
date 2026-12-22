# SCRAP 0.6.0 architecture

## Desktop shell

- Tauri 2 hosts the Windows desktop application.
- Rust owns the agent controller, workspace access, tool validation and execution.
- TypeScript renders the interface and sends requests to Rust through Tauri commands/events.
- CSS owns the visual system.

## Implemented

- Dark chat interface with Projects and Other Chats sections.
- Native project-folder picker.
- Server URL and optional token configuration.
- Ollama model discovery through the SCRAP Server.
- Rust-owned agent loop using Ollama native `tool_calls`.
- Workspace-scoped `list_files`, `read_file`, and `write_file` tools.
- Restricted `run_command` executor using a fixed command allowlist and no shell interpolation.
- Tauri activity events for model requests, tool starts, successes and failures; the UI renders them in the conversation.

## Not implemented yet

- Persistent conversations and turn recovery.
- File diff review, staged changes and rollback.
- User approval prompts for additional command capabilities.
- Broad language/framework-specific diagnostics.
- Project indexing beyond on-demand file listing and reading.
- Streaming assistant tokens.

## Agent turn lifecycle

A turn is a persisted unit of work in the planned architecture. The current implementation keeps the conversation in memory and performs up to 12 model/tool cycles per turn.

The current lifecycle is:

`queued -> connecting -> model_request -> tool_execution -> completed`

A turn can also fail on server, model, or tool errors. Tool activity is emitted to the frontend as it occurs.

## Tool execution contract

Every tool has:
- A stable name and JSON input schema.
- A fixed executor selected by the Rust registry.
- Workspace path validation for filesystem operations.
- A structured result, including errors.

The model may request actions, but Rust selects the executor by an allowlisted tool name. Model-generated plain text that resembles JSON is not treated as an executable tool call.

## Current tool policy

- `list_files`: list one directory inside the selected workspace.
- `read_file`: read text files up to 150 KB inside the selected workspace.
- `write_file`: create or replace files up to 250 KB; parent directories must already exist.
- `run_command`: run only the supported fixed command list; arbitrary shell commands are rejected.

File writes are direct in 0.6.0. Users should back up important projects and inspect changes in their editor or version control.

## Verification

Diagnostics are capability-based: a command is reported as successful only when it actually exits successfully. Missing commands and failed checks are reported as tool errors, not successful verification.
