"""Credential-scoped HTTPS transport for the opt-in Ollama tunnel."""

import json
from http.client import HTTPSConnection, HTTPException
from time import monotonic

from backend.app.config import get_setting
from backend.app.reply_stream import active_reply, report

HOST = "ollama-goldwise.levanquang.com"
MODEL = "qwen3:1.7b"
MAX_REPLY = 32768
_health: tuple[float, bool] = (0, False)
_inference_until = 0.0


def credentials() -> tuple[str, str] | None:
    if get_setting("GOLDWISE_AI_MODE") != "portfolio":
        return None
    client_id = get_setting("GOLDWISE_OLLAMA_ACCESS_ID")
    secret = get_setting("GOLDWISE_OLLAMA_ACCESS_SECRET")
    return (client_id, secret) if client_id and secret else None


def _request(path: str, payload: dict | None, access: tuple[str, str], timeout: int) -> dict:
    # A single HTTPS hop to the configured project hostname. Redirects are never followed.
    connection = HTTPSConnection(HOST, timeout=timeout)
    headers = {
        "CF-Access-Client-Id": access[0],
        "CF-Access-Client-Secret": access[1],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    try:
        connection.request("GET" if payload is None else "POST", path,
                           body=None if payload is None else json.dumps(payload).encode(), headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("Ollama tunnel unavailable")
        data = response.read(MAX_REPLY + 1)
        if len(data) > MAX_REPLY:
            raise ValueError("Ollama response too large")
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError("Unexpected Ollama response")
        return result
    finally:
        connection.close()


def online(access: tuple[str, str]) -> bool:
    global _health
    if monotonic() < _health[0]:
        return _health[1]
    try:
        ready = _request("/health", None, access, 2).get("ready") is True
    except (OSError, HTTPException, ValueError):
        ready = False
    _health = (monotonic() + 15, ready)
    return ready


def chat(payload: dict, access: tuple[str, str]) -> dict:
    if active_reply.get() is None:
        return _request("/api/chat", payload, access, 15)
    report("inference")
    result = stream_chat(payload, access)
    # Gateways deployed before NDJSON support reject stream=true before inference.
    if result is None:
        return _request("/api/chat", payload, access, 15)
    return result


def stream_chat(payload: dict, access: tuple[str, str]) -> dict | None:
    connection = HTTPSConnection(HOST, timeout=20)
    control = active_reply.get()
    if control is None:
        raise RuntimeError("Streaming requires a reply context")
    parts: list[str] = []
    size = 0
    received = 0
    try:
        connection.connect()
        control.attach(connection.sock)
        connection.request("POST", "/api/chat", json.dumps({**payload, "stream": True}).encode(), {
            "CF-Access-Client-Id": access[0], "CF-Access-Client-Secret": access[1],
            "Content-Type": "application/json", "Accept": "application/x-ndjson",
        })
        with connection.getresponse() as response:
            if response.status == 422:
                return None
            if response.status != 200:
                raise OSError("Ollama tunnel unavailable")
            while line := response.readline(MAX_REPLY + 1):
                received += len(line)
                if len(line) > MAX_REPLY or received > 8 * MAX_REPLY:
                    raise ValueError("Ollama stream too large")
                frame = json.loads(line)
                if not isinstance(frame, dict) or frame.get("error"):
                    raise ValueError("Invalid Ollama stream")
                message = frame.get("message")
                delta = message.get("content", "") if isinstance(message, dict) else ""
                if not isinstance(delta, str):
                    raise ValueError("Invalid Ollama content")
                if delta:
                    if not parts:
                        report("receiving")
                    size += len(delta.encode())
                    if size > MAX_REPLY:
                        raise ValueError("Ollama output too large")
                    parts.append(delta)
                if frame.get("done") is True:
                    return {**frame, "message": {"content": "".join(parts)}}
        raise ValueError("Incomplete Ollama stream")
    except (OSError, HTTPException, ValueError):
        control.check()
        raise
    finally:
        connection.close()


def inference_verified() -> bool:
    return monotonic() < _inference_until


def mark_inference() -> None:
    global _inference_until
    _inference_until = monotonic() + 300


def mark_offline() -> None:
    global _health, _inference_until
    _inference_until = 0.0
    _health = (monotonic() + 15, False)
