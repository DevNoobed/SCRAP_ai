# SCRAP Desktop

Current desktop version: **0.2.2**.

The Windows desktop client for SCRAP. It connects to your Ubuntu SCRAP Server; the AI model and agent tools run on the server, not on this PC.

## Server

Default address: `http://192.168.0.147:8000`

Install and start the server by following [server/README.md](server/README.md) on the Ubuntu machine. Configure the matching access token in **Server settings** inside the desktop app.

## Windows requirements

- Windows 10/11, 64-bit
- Reachable SCRAP Server on your local network

You do not need Python, Ollama, or a model installed on Windows when using the packaged installer.

## First use

1. Install SCRAP using the Windows setup file from GitHub Releases.
2. Start the SCRAP Server on Ubuntu.
3. Open SCRAP Desktop and choose **Server settings**.
4. Confirm the address `http://192.168.0.147:8000` and enter the server token configured in the server's `.env`.
5. Select a server workspace name (default: `default`).
6. Ask SCRAP to inspect or edit files inside that server workspace.

## Preview limitations

This is an early preview. Projects must currently exist on the Ubuntu server inside its configured workspace root. File tools are enabled; terminal execution, streaming tokens, persistent sessions and diff review are still being developed.
