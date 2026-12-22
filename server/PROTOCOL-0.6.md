# SCRAP 0.6 server protocol

The server is an Ollama gateway. The Rust desktop application owns the
coding-agent loop, workspace access, tool execution, approvals, and diffs.

## Responsibilities

- **Server:** authenticate desktop requests, discover installed models, proxy
  Ollama chat requests, and preserve native tool calls and tool results.
- **Desktop:** create turns, send tool schemas, validate model tool calls,
  request permissions, execute workspace tools, and return tool results to
  Ollama in the next chat request.

The server must never silently execute project tools or shell commands.

## Endpoints

- `GET /v1/health`: existing server/Ollama health check.
- `GET /v1/capabilities`: protocol and feature discovery.
- `GET /v1/models`: existing compatible list of installed model names.
- `GET /v1/models/details`: model names plus Ollama metadata.
- `POST /v1/ollama/chat`: authenticated transparent proxy to
  `POST /api/chat`. Supports native `tools`, tool-call assistant messages,
  tool result messages, and NDJSON streaming.

## Native tool-call cycle

1. Desktop sends messages and JSON tool definitions to `/v1/ollama/chat`.
2. Ollama returns an assistant message with `tool_calls`.
3. Desktop validates each tool name and argument schema.
4. Desktop requests permission when required and executes the tool locally.
5. Desktop appends the assistant tool-call message and corresponding tool
   result messages to the conversation.
6. Desktop sends the updated messages back to Ollama.
7. The loop ends only when the model returns a normal assistant response,
   the user cancels, or a configured limit is reached.

Tool calls and tool results must be passed through unchanged. The model's
plain-text JSON is not an executable tool call.

## Security

Set a strong `SCRAP_API_TOKEN` before allowing other devices to connect.
Keep Ollama bound to localhost; expose only the SCRAP API to trusted LAN
devices. Do not expose this development server directly to the public internet.
Terminal execution and workspace permissions belong in the desktop app.
