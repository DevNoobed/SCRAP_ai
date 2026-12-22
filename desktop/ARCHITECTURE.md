# SCRAP 0.6.0 architecture

## Desktop shell

- Tauri 2 hosts the Windows desktop application.
- Rust owns native capabilities and will own the agent controller, workspace access, permissions and persistence.
- TypeScript renders the interface and sends requests to Rust through Tauri commands/events.
- CSS owns the visual system.

## Current implementation

The first milestone creates the Tauri/Vite application under `desktop/`.

Implemented:
- Sketch-inspired dark layout.
- Projects and Other Chats sidebar sections.
- New-chat navigation (currently in memory).
- Model selector presentation (currently local UI state).
- Native project-folder picker.
- Message composer and conversation bubbles.

Not implemented yet:
- Ollama connection and live model list.
- Persistent conversations and turns.
- Agent loop and native tool-call parsing.
- Project indexing and source-file tools.
- Approval system, diff review and rollback.
- Syntax diagnostics and test runner.

## Planned Rust modules

The agent engine should remain independent of Tauri UI code so it can be tested without launching the desktop application.

```text
src-tauri/src/
  agent/
    controller.rs
    loop.rs
    prompts.rs
    tools/
      mod.rs
      registry.rs
      filesystem.rs
      terminal.rs
  conversations/
    mod.rs
    storage.rs
    turns.rs
  workspace/
    mod.rs
    index.rs
    changes.rs
  ollama/
    mod.rs
    client.rs
  permissions/
    mod.rs
  lib.rs
  main.rs
```

## Agent turn lifecycle

A turn is a persisted unit of work, not one model response. It may contain multiple model requests, tool calls, tool results, approval requests, activity events and verification results.

Expected lifecycle:

`queued -> understanding -> planning -> working -> waiting_approval -> verifying -> completed`

Terminal states also include `failed` and `cancelled`. The implementation must persist intermediate events so an interrupted turn can be diagnosed and, where safe, resumed.

## Tool execution contract

Every tool must have:
- A stable name and JSON input schema.
- Validated arguments.
- A permission policy.
- A workspace-scoped executor.
- A structured result, including errors.

The model may request actions, but Rust validates and executes them. Model-generated text that resembles JSON is not treated as an executable tool call.

## Verification

Diagnostics should be capability-based: detect installed language tooling and report which checks were actually run. A missing compiler or linter is a skipped check, not a successful check. Terminal execution requires explicit approval and is not considered a security sandbox.
