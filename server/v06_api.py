"""SCRAP 0.6 server discovery endpoints.

The desktop agent owns project tools and permissions. This API exposes
model capabilities and installed model metadata; /v1/ollama/chat in main.py
remains the transparent Ollama tool-call transport.
"""
import os

import requests
from fastapi import APIRouter, Header, HTTPException

router = APIRouter()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("SCRAP_DEFAULT_MODEL", "qwen2.5-coder:1.5b")
API_TOKEN = os.getenv("SCRAP_API_TOKEN", "").strip()


def require_token(token: str | None) -> None:
    if API_TOKEN and token != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid SCRAP server token")


@router.get("/v1/capabilities")
def capabilities(x_scrap_token: str | None = Header(default=None)):
    """Describe the server protocol so desktop clients can adapt safely."""
    require_token(x_scrap_token)
    return {
        "server_version": "0.6.0-dev",
        "protocol_version": 1,
        "model_backend": "ollama",
        "features": {
            "native_tool_call_passthrough": True,
            "streaming_ndjson": True,
            "installed_model_discovery": True,
            "server_side_project_tools": False,
        },
        "tool_execution": "desktop",
    }


@router.get("/v1/models/details")
def model_details(x_scrap_token: str | None = Header(default=None)):
    """Return installed Ollama models with metadata, without loading them."""
    require_token(x_scrap_token)
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=8)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as error:
        raise HTTPException(status_code=503, detail=f"Cannot reach Ollama: {error}") from error
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Ollama returned invalid model metadata") from error

    models = []
    for item in payload.get("models", []):
        details = item.get("details") or {}
        models.append({
            "name": item.get("name", ""),
            "size": item.get("size"),
            "modified_at": item.get("modified_at"),
            "digest": item.get("digest"),
            "family": details.get("family"),
            "families": details.get("families"),
            "parameter_size": details.get("parameter_size"),
            "quantization_level": details.get("quantization_level"),
        })

    return {"models": models, "default": DEFAULT_MODEL}
