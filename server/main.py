import os
from typing import Any

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("SCRAP_DEFAULT_MODEL", "qwen2.5-coder:1.5b")
API_TOKEN = os.getenv("SCRAP_API_TOKEN", "").strip()

app = FastAPI(title="SCRAP Server", version="0.6.0-dev")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

from v06_api import router as v06_router

app.include_router(v06_router)


def authorize(token: str | None) -> None:
    if API_TOKEN and token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid SCRAP server token")


@app.get("/v1/health")
def health():
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        response.raise_for_status()
        return {
            "status": "online",
            "ollama": "connected",
            "models": len(response.json().get("models", [])),
            "version": app.version,
        }
    except requests.RequestException:
        return {
            "status": "online",
            "ollama": "offline",
            "models": 0,
            "version": app.version,
        }


@app.get("/v1/models")
def models(x_scrap_token: str | None = Header(default=None)):
    """Backwards-compatible compact list of installed Ollama model names."""
    authorize(x_scrap_token)
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=8)
        response.raise_for_status()
        return {
            "models": [item["name"] for item in response.json().get("models", [])],
            "default": DEFAULT_MODEL,
        }
    except requests.RequestException as error:
        raise HTTPException(status_code=503, detail=f"Cannot reach Ollama: {error}") from error
    except (KeyError, ValueError) as error:
        raise HTTPException(status_code=502, detail="Ollama returned invalid model metadata") from error


@app.post("/v1/ollama/chat")
def ollama_chat(payload: dict[str, Any], x_scrap_token: str | None = Header(default=None)):
    """Transparent Ollama chat proxy; tool execution belongs to the desktop agent."""
    authorize(x_scrap_token)

    model = payload.get("model")
    messages = payload.get("messages")
    if not isinstance(model, str) or not model.strip():
        raise HTTPException(status_code=422, detail="A model name is required")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(status_code=422, detail="A non-empty messages array is required")
    if any(not isinstance(message, dict) for message in messages):
        raise HTTPException(status_code=422, detail="Every message must be an object")
    if "tools" in payload and not isinstance(payload["tools"], list):
        raise HTTPException(status_code=422, detail="tools must be an array")
    if "stream" in payload and not isinstance(payload["stream"], bool):
        raise HTTPException(status_code=422, detail="stream must be a boolean")

    streaming = payload.get("stream", False)
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=(10, 600),
            stream=streaming,
        )
        response.raise_for_status()

        if streaming:
            def chunks():
                try:
                    for line in response.iter_lines():
                        if line:
                            yield line + b"\\n"
                finally:
                    response.close()

            return StreamingResponse(
                chunks(),
                media_type="application/x-ndjson",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )

        try:
            return response.json()
        except ValueError as error:
            raise HTTPException(status_code=502, detail="Ollama returned invalid JSON") from error
    except requests.RequestException as error:
        raise HTTPException(status_code=503, detail=f"Cannot reach Ollama: {error}") from error
