"""Loopback-only gateway for the protected Cloudflare Tunnel route."""

import json
from http.client import HTTPConnection, HTTPException as HTTPClientError
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from backend.app.ollama_tunnel import MAX_REPLY, MODEL

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
slot = BoundedSemaphore(1)


def forward(path: str, body: bytes | None, timeout: int):
    connection = HTTPConnection("127.0.0.1", 11435, timeout=timeout)
    try:
        connection.request("POST" if body is not None else "GET", path, body,
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("Ollama unavailable")
        data = response.read(MAX_REPLY + 1)
        if len(data) > MAX_REPLY:
            raise ValueError("Ollama response too large")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError("Invalid Ollama response")
        return result
    except (OSError, HTTPClientError, ValueError):
        raise HTTPException(503, "Local Ollama unavailable") from None
    finally:
        connection.close()


@app.get("/health")
def health():
    models = forward("/api/tags", None, 1).get("models", [])
    return {"ready": isinstance(models, list) and any(isinstance(model, dict) and model.get("name") == MODEL for model in models)}


@app.post("/api/chat")
async def chat(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 24576:
            raise HTTPException(413, "Request too large")
        body.extend(chunk)
    try:
        payload = json.loads(body)
        if not isinstance(payload, dict) or payload.get("model") != MODEL or payload.get("stream") is not False:
            raise ValueError("Unsupported request")
    except ValueError:
        raise HTTPException(422, "Unsupported Ollama request") from None
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "Local Ollama busy")
    try:
        return await run_in_threadpool(forward, "/api/chat", bytes(body), 15)
    finally:
        slot.release()
